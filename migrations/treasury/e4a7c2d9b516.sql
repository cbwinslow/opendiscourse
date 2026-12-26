CREATE TABLE IF NOT EXISTS treasury.published_table (
	table_name TEXT NOT NULL,
	dataset TEXT NOT NULL,
	title TEXT NOT NULL,
	description TEXT NOT NULL,
	row_means TEXT NOT NULL,
	update_frequency TEXT NOT NULL,
	api_path TEXT NOT NULL,
	first_date DATE,
	last_date DATE,
	last_updated DATE,
	PRIMARY KEY (table_name)
);

COMMENT ON TABLE treasury.published_table IS 'Start here: every table the Treasury publishes in Fiscal Data, what it is about and what one row means.';

CREATE TABLE IF NOT EXISTS treasury.published_column (
	table_name TEXT NOT NULL,
	position SMALLINT NOT NULL,
	column_name TEXT NOT NULL,
	title TEXT NOT NULL,
	published_type TEXT NOT NULL,
	stored_type TEXT,
	meaning TEXT NOT NULL,
	PRIMARY KEY (table_name, column_name),
	FOREIGN KEY(table_name) REFERENCES treasury.published_table (table_name)
);

COMMENT ON TABLE treasury.published_column IS 'Every column the Treasury publishes, with its own title and meaning.';

COMMENT ON COLUMN treasury.published_column.stored_type IS 'Empty for a column that only repeats a part of record_date and is not stored.';

CREATE TABLE IF NOT EXISTS treasury.table_file (
	table_name TEXT NOT NULL,
	year SMALLINT NOT NULL,
	row_count INTEGER NOT NULL,
	stated_count INTEGER NOT NULL,
	loaded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	source_artifact_id UUID NOT NULL,
	PRIMARY KEY (table_name, year),
	FOREIGN KEY(table_name) REFERENCES treasury.published_table (table_name),
	FOREIGN KEY(source_artifact_id) REFERENCES ingest.artifact (artifact_id)
);

COMMENT ON TABLE treasury.table_file IS 'The kept file each table, or year of a table, was loaded from.';

COMMENT ON COLUMN treasury.table_file.year IS 'The year the file holds; 0 when it holds the whole table.';

COMMENT ON COLUMN treasury.table_file.stated_count IS 'Rows the Treasury says there are. Larger than row_count where it serves fewer than it states.';

CREATE TABLE IF NOT EXISTS treasury.adjustment_public_debt_transactions_cash_basis (
	record_date DATE,
	transaction_type TEXT,
	adj_type TEXT,
	adj_type_desc TEXT,
	adj_today_amt NUMERIC,
	adj_mtd_amt NUMERIC,
	adj_fytd_amt NUMERIC,
	table_nbr TEXT,
	table_nm TEXT,
	sub_table_name TEXT,
	src_line_nbr BIGINT
);

CREATE INDEX IF NOT EXISTS adjustment_public_debt_transactions_cash_basis_record_date_idx ON treasury.adjustment_public_debt_transactions_cash_basis (record_date);

COMMENT ON TABLE treasury.adjustment_public_debt_transactions_cash_basis IS 'Adjustment of Public Debt Transactions to Cash Basis. Each row represents the adjustment amounts for record_date, month-to-date, and year-to-date.';

COMMENT ON COLUMN treasury.adjustment_public_debt_transactions_cash_basis.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.adjustment_public_debt_transactions_cash_basis.transaction_type IS 'Indicates whether the transaction amount represents cash basis adjustments to public debt issues or redemptions.';

COMMENT ON COLUMN treasury.adjustment_public_debt_transactions_cash_basis.adj_type IS 'Tier one of a two-tier hierarchy for capturing cash basis adjustments of public debt transactions for various security types.';

COMMENT ON COLUMN treasury.adjustment_public_debt_transactions_cash_basis.adj_type_desc IS 'Tier two of a two-tier hierarchy for capturing cash basis adjustments of public debt transactions for various security types. This field only contains non-null values for records with an adjustment type of Discount on New Issues, Bills (-), and Bonds and Notes (-).';

COMMENT ON COLUMN treasury.adjustment_public_debt_transactions_cash_basis.adj_today_amt IS 'The total value of cash basis adjustments to public debt issues or redemptions for the day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.adjustment_public_debt_transactions_cash_basis.adj_mtd_amt IS 'The month to date value of cash basis adjustments to public debt issues or redemptions for the month. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.adjustment_public_debt_transactions_cash_basis.adj_fytd_amt IS 'The fiscal year to date value of cash basis adjustments to public debt issues or redemptions for the fiscal year. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.adjustment_public_debt_transactions_cash_basis.table_nbr IS 'The corresponding table number in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.adjustment_public_debt_transactions_cash_basis.table_nm IS 'The name of the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.adjustment_public_debt_transactions_cash_basis.sub_table_name IS 'Additional detail about the corresponding table in the Daily Treasury Statement. Null values contained within this field are due to DTS structure changes which occurred in September 2022.';

COMMENT ON COLUMN treasury.adjustment_public_debt_transactions_cash_basis.src_line_nbr IS 'Indicates the row of the corresponding table on the Daily Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Daily Treasury Statement and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.agriculture_disaster_relief_trust_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.agriculture_disaster_relief_trust_fund_expected IS 'Agriculture Disaster Relief Trust Fund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_expected.fiscal_year_expected_thous_amt IS 'Amount associated with Line Item Description Or Code. (in Thousands)';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.agriculture_disaster_relief_trust_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.agriculture_disaster_relief_trust_fund_results IS 'Agriculture Disaster Relief Trust Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_results.fiscal_year_thous_amt IS 'Amount associated with Line Item Description Or Code. (in Thousands)';

COMMENT ON COLUMN treasury.agriculture_disaster_relief_trust_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.airport_airway_trust_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_mil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.airport_airway_trust_fund_expected IS 'Airport and Airway Trust Fund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_expected.fiscal_year_expected_mil_amt IS 'Amount associated with Line Item Description Or Code. (in Millions)';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.airport_airway_trust_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	line_item_desc TEXT,
	irc_section_cd TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.airport_airway_trust_fund_results IS 'Airport and Airway Trust Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_results.line_item_desc IS 'Description of operating, budget, or other line item.';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_results.irc_section_cd IS 'The Internal Revenue Code section associated with the line item.';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.airport_airway_trust_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.auctions_query (
	record_date DATE,
	cusip TEXT,
	security_type TEXT,
	security_term TEXT,
	auction_date DATE,
	issue_date DATE,
	maturity_date DATE,
	price_per100 TEXT,
	accrued_int_per100 NUMERIC,
	accrued_int_per1000 NUMERIC,
	adj_accrued_int_per1000 NUMERIC,
	adj_price NUMERIC,
	allocation_pctage NUMERIC,
	allocation_pctage_decimals NUMERIC,
	announcemtd_cusip TEXT,
	announcemt_date DATE,
	auction_format TEXT,
	avg_med_discnt_rate NUMERIC,
	avg_med_investment_rate NUMERIC,
	avg_med_price TEXT,
	avg_med_discnt_margin NUMERIC,
	avg_med_yield NUMERIC,
	back_dated TEXT,
	back_dated_date DATE,
	bid_to_cover_ratio NUMERIC,
	callable TEXT,
	call_date DATE,
	called_date DATE,
	cash_management_bill_cmb TEXT,
	closing_time_comp TEXT,
	closing_time_noncomp TEXT,
	comp_accepted NUMERIC,
	comp_bid_decimals BIGINT,
	comp_tendered NUMERIC,
	comp_tenders_accepted TEXT,
	corpus_cusip TEXT,
	cpi_base_reference_period TEXT,
	currently_outstanding NUMERIC,
	dated_date DATE,
	direct_bidder_accepted NUMERIC,
	direct_bidder_tendered NUMERIC,
	est_pub_held_mat_by_type_amt NUMERIC,
	fima_included TEXT,
	fima_noncomp_accepted NUMERIC,
	fima_noncomp_tendered NUMERIC,
	first_int_period TEXT,
	first_int_payment_date DATE,
	floating_rate TEXT,
	frn_index_determination_date DATE,
	frn_index_determination_rate NUMERIC,
	high_discnt_rate NUMERIC,
	high_investment_rate NUMERIC,
	high_price NUMERIC,
	high_discnt_margin NUMERIC,
	high_yield NUMERIC,
	index_ratio_on_issue_date NUMERIC,
	indirect_bidder_accepted NUMERIC,
	indirect_bidder_tendered NUMERIC,
	int_payment_frequency TEXT,
	int_rate NUMERIC,
	low_discnt_rate NUMERIC,
	low_investment_rate NUMERIC,
	low_price NUMERIC,
	low_discnt_margin NUMERIC,
	low_yield NUMERIC,
	mat_date DATE,
	max_comp_award BIGINT,
	max_noncomp_award BIGINT,
	max_single_bid BIGINT,
	min_bid_amt BIGINT,
	min_strip_amt BIGINT,
	min_to_issue NUMERIC,
	multiples_to_bid NUMERIC,
	multiples_to_issue NUMERIC,
	nlp_exclusion_amt BIGINT,
	nlp_reporting_threshold BIGINT,
	noncomp_accepted NUMERIC,
	noncomp_tenders_accepted TEXT,
	offering_amt NUMERIC,
	original_cusip TEXT,
	original_dated_date DATE,
	original_issue_date DATE,
	original_security_term TEXT,
	pdf_filenm_announcemt TEXT,
	pdf_filenm_comp_results TEXT,
	pdf_filenm_noncomp_results TEXT,
	primary_dealer_accepted NUMERIC,
	primary_dealer_tendered NUMERIC,
	ref_cpi_on_dated_date NUMERIC,
	ref_cpi_on_issue_date NUMERIC,
	reopening TEXT,
	security_term_day_month TEXT,
	security_term_week_year TEXT,
	series TEXT,
	soma_accepted NUMERIC,
	soma_holdings BIGINT,
	soma_included TEXT,
	soma_tendered NUMERIC,
	spread NUMERIC,
	std_int_payment_per1000 NUMERIC,
	strippable TEXT,
	tiin_conversion_factor_per1000 NUMERIC,
	total_accepted NUMERIC,
	total_tendered NUMERIC,
	treas_retail_accepted NUMERIC,
	treas_retail_tenders_accepted TEXT,
	unadj_accrued_int_per1000 NUMERIC,
	unadj_price NUMERIC,
	xml_filenm_announcemt TEXT,
	xml_filenm_comp_results TEXT,
	inflation_index_security TEXT,
	tint_cusip_1 TEXT,
	tint_cusip_2 TEXT,
	pdf_filenm_spec_announcemt TEXT
);

COMMENT ON TABLE treasury.auctions_query IS 'Treasury Securities Auctions Data. Each row represents a Treasury security being auctioned/announced, which is represented by a unique CUSIP identifier. CUSIP and Issue Date are the unique identifiers. Each CUSIP is provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau.';

COMMENT ON COLUMN treasury.auctions_query.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.auctions_query.cusip IS 'A unique nine-character combination assigned to the security being announced/auctioned. They are provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association.';

COMMENT ON COLUMN treasury.auctions_query.security_type IS 'The kind of marketable security that is being announced/auctioned. This is determined by the length to maturity.';

COMMENT ON COLUMN treasury.auctions_query.security_term IS 'The term of the security.';

COMMENT ON COLUMN treasury.auctions_query.auction_date IS 'This is the date on which the auction of the security being announced/auctioned is held.';

COMMENT ON COLUMN treasury.auctions_query.issue_date IS 'Date when security being announced/auctioned is delivered to the investor in exchange for payment';

COMMENT ON COLUMN treasury.auctions_query.maturity_date IS 'Date which the face value, or inflation-adjusted principal of the security being announced/auctioned is paid to investor. Security also ceases to earn interest on this date.';

COMMENT ON COLUMN treasury.auctions_query.price_per100 IS 'The price of a security per 100 dollars.';

COMMENT ON COLUMN treasury.auctions_query.accrued_int_per100 IS 'The amount of accrued interest an investor pays per $100.';

COMMENT ON COLUMN treasury.auctions_query.accrued_int_per1000 IS 'The amount of accrued interest an investor pays per $1,000.';

COMMENT ON COLUMN treasury.auctions_query.adj_accrued_int_per1000 IS 'The interest accrued per $1,000 from dated date to issue date adjusted by Index Ratio in effect on the issue date.';

COMMENT ON COLUMN treasury.auctions_query.adj_price IS 'Coupon rate or annual percentage rate paid on face value of the security being auctioned adjusted for inflation. Applies only to Treasury Inflation Protected Securities (TIPS).';

COMMENT ON COLUMN treasury.auctions_query.allocation_pctage IS 'Percentage determined at auction to prorate and award securities accepted at the high rate, yield, or discount margin. When the total amount of bids tendered exceeds the public offering amount, bids at the highest accepted rate, yield, or discount margin are only awarded a portion of their bid based on this percentage.';

COMMENT ON COLUMN treasury.auctions_query.allocation_pctage_decimals IS 'The number of decimals that will be used when allocating the awards at the high rate/yield.';

COMMENT ON COLUMN treasury.auctions_query.announcemtd_cusip IS 'CUSIP number that the security was originally announced as. Applies only to unscheduled reopenings.';

COMMENT ON COLUMN treasury.auctions_query.announcemt_date IS 'This is the date when notification the security being announced/auctioned is made to the public. This notification states the terms and conditions of the securities to be auctioned, including the auction date, offering amount, and auction format.';

COMMENT ON COLUMN treasury.auctions_query.auction_format IS 'Type of auction method used. Since 1980, the Treasury has used three types of formats to auction its marketable securities: single-price, multiple-price, and price-based. Single-price - Investors making competitive bids specify the rate, yield, or discount margin they are willing to receive for the use of their funds. Successful bidders pay the price equivalent to the highest accepted rate, yield, or discount margin regardless of the rate, yield, or discount margin they bid. All Treasury securities auctions are now single-price. Multiple-price - Investors making competitive bids specify the rate, yield, or discount margin they are willing to receive for the use of their funds. Successful competitive bidders pay the price equivalent to the rate, yield, or discount margin they bid. Price-based - Investors making competitive bids specify the price they are willing to pay for the security. Successful competitive bidders are awarded securities at the price they each bid at the auction.';

COMMENT ON COLUMN treasury.auctions_query.avg_med_discnt_rate IS '(Bills only) In a single-price auction, 50 percent of the amount of accepted competitive tenders is tendered at or below the median rate. In a multiple-price auction, the average is the weighted average of all accepted competitive rates. In a price-based auction, it is the rate associated with the weighted average of all accepted competitive prices.';

COMMENT ON COLUMN treasury.auctions_query.avg_med_investment_rate IS 'For mulit-price auctions. Is the bill''s yield based on the purchase price, discount, and a 365- or 366-day year. The Coupon Equivalent can be used to compare the yield on a discount bill to the yield on a nominal coupon bond that pays semiannual interest.';

COMMENT ON COLUMN treasury.auctions_query.avg_med_price IS 'In a multiple-price auction, price associated with the weighted average yield of accepted and awarded bids. In a price-based auction, weighted average price of all accepted and awarded bids. Not applicable to single-price auctions.';

COMMENT ON COLUMN treasury.auctions_query.avg_med_discnt_margin IS '(FRN only) In a single-price auction, 50 percent of the amount of accepted competitive tenders is tendered at or below the median discount margin. In a multiple-price auction, the average is the weighted average of all accepted competitive discount margins. In a price-based auction, it is the discount margin associated with the weighted average of all accepted competitive prices.';

COMMENT ON COLUMN treasury.auctions_query.avg_med_yield IS 'Yield/Rate where 50% of the accepted competitive tenders is reached.';

COMMENT ON COLUMN treasury.auctions_query.back_dated IS 'The date that the security announced/auctioned begins accruing interest. Will only appear if backdated equals Y.';

COMMENT ON COLUMN treasury.auctions_query.back_dated_date IS 'The length of the first interest payment period. Applies to Notes, Bonds, and TIPS.';

COMMENT ON COLUMN treasury.auctions_query.bid_to_cover_ratio IS 'The total par amount received divided by the total par amount awarded in the security being auctioned. It excludes bids by, and awards to, System Open Market Account (SOMA).';

COMMENT ON COLUMN treasury.auctions_query.callable IS 'Indicates if the security is subject a call provision. When Treasury exercises its options to call a security it intervenes prior to the security''s original maturity date and redeems the security.';

COMMENT ON COLUMN treasury.auctions_query.call_date IS 'Earliest date the security being announced/issued is subject to a call provision.';

COMMENT ON COLUMN treasury.auctions_query.called_date IS 'The date that a security was called to maturity';

COMMENT ON COLUMN treasury.auctions_query.cash_management_bill_cmb IS 'Special Bills offered occasionally as Treasury borrowing needs warrant. Cash Management Bills may not be purchased in TreasuryDirect.';

COMMENT ON COLUMN treasury.auctions_query.closing_time_comp IS 'The time that competitive bids are no longer accepted into the auction.';

COMMENT ON COLUMN treasury.auctions_query.closing_time_noncomp IS 'The time that noncompetitive bids are no longer accepted into the auction.';

COMMENT ON COLUMN treasury.auctions_query.comp_accepted IS 'The dollar amount of competitive bids awarded in the auction';

COMMENT ON COLUMN treasury.auctions_query.comp_bid_decimals IS 'The number decimal positions for entry into TAAPS in the rate and yield fields.';

COMMENT ON COLUMN treasury.auctions_query.comp_tendered IS 'The dollar amount of competitive bids received in the auction';

COMMENT ON COLUMN treasury.auctions_query.comp_tenders_accepted IS 'Y/N field that tells investors if competitive tenders are accepted into the auction.';

COMMENT ON COLUMN treasury.auctions_query.corpus_cusip IS 'The CUSIP number for the principal portion (excludes interest payments) of the security being announced/auctioned. Applies to Note, Bonds, and TIPS only.';

COMMENT ON COLUMN treasury.auctions_query.cpi_base_reference_period IS 'Consumer price index base period from the Bureau of Labor Statistics.';

COMMENT ON COLUMN treasury.auctions_query.currently_outstanding IS 'The dollar amount that has already been issued for this CUSIP.';

COMMENT ON COLUMN treasury.auctions_query.dated_date IS 'The date that the security being announced/auctioned begins accruing interest';

COMMENT ON COLUMN treasury.auctions_query.direct_bidder_accepted IS 'The dollar amount of non-primary dealer bids awarded in the auction';

COMMENT ON COLUMN treasury.auctions_query.direct_bidder_tendered IS 'The dollar amount of non-primary dealers bids received in the auction';

COMMENT ON COLUMN treasury.auctions_query.est_pub_held_mat_by_type_amt IS 'The total amount of publicly held Notes/Bonds/TIPS maturing/called on a specific date.';

COMMENT ON COLUMN treasury.auctions_query.fima_included IS 'Indicates if Foreign International Monetary Authority (FIMA) bids are included in reaching the offering amount for the auction.';

COMMENT ON COLUMN treasury.auctions_query.fima_noncomp_accepted IS 'The total amount of noncompetitive FIMA bids accepted in the auction.';

COMMENT ON COLUMN treasury.auctions_query.fima_noncomp_tendered IS 'The total amount of noncompetitive FIMA bids tendered in the auction.';

COMMENT ON COLUMN treasury.auctions_query.first_int_period IS 'The first interest payment date for a security.';

COMMENT ON COLUMN treasury.auctions_query.first_int_payment_date IS 'Date the first interest payment will be paid to the investor.';

COMMENT ON COLUMN treasury.auctions_query.floating_rate IS 'Y/N field that tells investors if it''s a floating rate note.';

COMMENT ON COLUMN treasury.auctions_query.frn_index_determination_date IS 'The date used for the FRN determination index.';

COMMENT ON COLUMN treasury.auctions_query.frn_index_determination_rate IS 'The rate used for the FRN index.';

COMMENT ON COLUMN treasury.auctions_query.high_discnt_rate IS 'In single- and multiple-price auctions, the highest rate accepted and awarded. Applies to bills only.';

COMMENT ON COLUMN treasury.auctions_query.high_investment_rate IS 'For mulit-price auctions. The bill''s yield based on the purchase price, discount, and a 365- or 366-day year. The Coupon Equivalent can be used to compare the yield on a discount bill to the yield on a nominal coupon bond that pays semiannual interest.';

COMMENT ON COLUMN treasury.auctions_query.high_price IS 'The price per $100 associated with the high rate/yield of the security being announced/auctioned.';

COMMENT ON COLUMN treasury.auctions_query.high_discnt_margin IS 'In single- and multiple-price auctions, the highest discount margin accepted and awarded. In a price-based auction, it is the discount margin associated with the lowest price accepted.';

COMMENT ON COLUMN treasury.auctions_query.high_yield IS 'In single- and multiple-price auctions, the highest yield accepted and awarded. Applies to notes, bonds, and TIPS.';

COMMENT ON COLUMN treasury.auctions_query.index_ratio_on_issue_date IS 'A field calculated by dividing the reference CPI on the issue date of the security by the Reference CPI on the original dated date of the security being announced/auctioned. Applies only to Treasury Inflation Protected Securities (TIPS).';

COMMENT ON COLUMN treasury.auctions_query.indirect_bidder_accepted IS 'The dollar amount of competitive bids received in the auction';

COMMENT ON COLUMN treasury.auctions_query.indirect_bidder_tendered IS 'The dollar amount of customer bids awarded in the auction';

COMMENT ON COLUMN treasury.auctions_query.int_payment_frequency IS 'The frequency of the interest payments paid to the investor. Coupons have semi-annual interest payments. Floating rate notes have quarterly interest payments.';

COMMENT ON COLUMN treasury.auctions_query.int_rate IS 'Coupon rate or annual percentage rate paid on face value of security.';

COMMENT ON COLUMN treasury.auctions_query.low_discnt_rate IS 'In a single-price auction, five percent of the amount of accepted competitive tenders was tendered at or below this rate. In a multiple-price auction, the lowest rate accepted and awarded to competitive bidders. Applies to bills only.';

COMMENT ON COLUMN treasury.auctions_query.low_investment_rate IS 'For mulit-price auctions. The bill''s yield based on the purchase price, discount, and a 365- or 366-day year. The Coupon Equivalent can be used to compare the yield on a discount bill to the yield on a nominal coupon bond that pays semiannual interest.';

COMMENT ON COLUMN treasury.auctions_query.low_price IS 'The price per $100 associated with the low rate/yield of the security being announced/auctioned. Applies to multipriced auctions only.';

COMMENT ON COLUMN treasury.auctions_query.low_discnt_margin IS 'In a single-price auction, five percent of the amount of accepted competitive tenders was tendered at or below this discount margin. In a multiple-price auction, the lowest discount margin accepted and awarded to competitive bidders. In a price-based auction, it is the discount margin associated with the highest price accepted at the auction';

COMMENT ON COLUMN treasury.auctions_query.low_yield IS 'In a single-price auction, five percent of the amount of accepted competitive tenders was tendered at or below this yield. In a multiple-price auction, the lowest yield accepted and awarded to competitive bidders. Applies to notes, bonds, and TIPS.';

COMMENT ON COLUMN treasury.auctions_query.mat_date IS 'This is the maturity date used to determine which securities to include in the Estimated Amount of Maturing Coupon Securities Held by the Public.';

COMMENT ON COLUMN treasury.auctions_query.max_comp_award IS 'The maximum dollar amount accepted into the competitive auction per dealer/household. Currently, this is 35% of the offering amount.';

COMMENT ON COLUMN treasury.auctions_query.max_noncomp_award IS 'The maximum dollar amount accepted into the noncompetitive auction per dealer/household. Currently, this is $5 million.';

COMMENT ON COLUMN treasury.auctions_query.max_single_bid IS 'The maximum dollar amount per single bid accepted into the competitive auction. Currently, this is 35% of the offering amount.';

COMMENT ON COLUMN treasury.auctions_query.min_bid_amt IS 'The smallest amount of a security that may be bid for in an auction. Currently, this is $100.';

COMMENT ON COLUMN treasury.auctions_query.min_strip_amt IS 'The minimum amount of a strip. Currently, this is $100.';

COMMENT ON COLUMN treasury.auctions_query.min_to_issue IS 'The minimum amount issued for an auction. Currently, this is $100.';

COMMENT ON COLUMN treasury.auctions_query.multiples_to_bid IS 'The multiple dollar amount in which the bids may be expressed.';

COMMENT ON COLUMN treasury.auctions_query.multiples_to_issue IS 'The multiple dollar amount in which a bid may be awarded in an auction.';

COMMENT ON COLUMN treasury.auctions_query.nlp_exclusion_amt IS 'The amount of holdings that you may exclude from the net long position calculation.';

COMMENT ON COLUMN treasury.auctions_query.nlp_reporting_threshold IS 'The amount an investor may subtract when calculating their net long position (NLP).';

COMMENT ON COLUMN treasury.auctions_query.noncomp_accepted IS 'The dollar amount of noncompetitive bids awarded in the auction';

COMMENT ON COLUMN treasury.auctions_query.noncomp_tenders_accepted IS 'Y/N field that tells investors if noncompetitive bids are allowed into an auction.';

COMMENT ON COLUMN treasury.auctions_query.offering_amt IS 'The dollar amount offered for purchase of the security being announced/auctioned.';

COMMENT ON COLUMN treasury.auctions_query.original_cusip IS 'CUSIP number that was announced. Only applies in the event of an unscheduled reopening';

COMMENT ON COLUMN treasury.auctions_query.original_dated_date IS 'The date that the original issue of the security being announced/auctioned began accruing interest.';

COMMENT ON COLUMN treasury.auctions_query.original_issue_date IS 'Date on which the security being announced/auctioned was issued for the first time.';

COMMENT ON COLUMN treasury.auctions_query.original_security_term IS 'The original security term for this security.';

COMMENT ON COLUMN treasury.auctions_query.pdf_filenm_announcemt IS 'The file name used for a specific announcement PDF on treasurydirect.gov.';

COMMENT ON COLUMN treasury.auctions_query.pdf_filenm_comp_results IS 'The file name used for a specific competitive results PDF on treasurydirect.gov.';

COMMENT ON COLUMN treasury.auctions_query.pdf_filenm_noncomp_results IS 'The file name used for a specific noncompetitive results PDF on treasurydirect.gov.';

COMMENT ON COLUMN treasury.auctions_query.primary_dealer_accepted IS 'The dollar amount of primary dealer bids awarded in the auction';

COMMENT ON COLUMN treasury.auctions_query.primary_dealer_tendered IS 'The dollar amount of primary dealer bids received in the auction';

COMMENT ON COLUMN treasury.auctions_query.ref_cpi_on_dated_date IS 'The reference CPI on the dated date of a security.';

COMMENT ON COLUMN treasury.auctions_query.ref_cpi_on_issue_date IS 'The reference CPI on the issue date of a security.';

COMMENT ON COLUMN treasury.auctions_query.reopening IS 'When additional amounts of previously issued securities are issued again rather than selling new issues of those securities. The reopened securities have the same maturity date and interest rate; however, as compared to the original securities, the reopened securities have a different issue date (which creates a shorter overall term), and usually, a different purchase price.';

COMMENT ON COLUMN treasury.auctions_query.security_term_day_month IS 'Length security being announced/auctioned is outstanding and accrues interest in days and months';

COMMENT ON COLUMN treasury.auctions_query.security_term_week_year IS 'Length security being announced/auctioned is outstanding and accrues interest in weeks and years';

COMMENT ON COLUMN treasury.auctions_query.series IS 'Description used to identify securities by maturity date. The series consist of one or two letters and the year the security being announced matures.';

COMMENT ON COLUMN treasury.auctions_query.soma_accepted IS 'The dollar amount of System Open Market Account (SOMA) bids awarded in the auction.';

COMMENT ON COLUMN treasury.auctions_query.soma_holdings IS 'The dollar amount of System Open Market Account (SOMA) holdings that matures when the security being announced/auctioned is issued.';

COMMENT ON COLUMN treasury.auctions_query.soma_included IS 'Indicates if System Open Market Account (SOMA) bids are included in reaching the offering amount for the auction.';

COMMENT ON COLUMN treasury.auctions_query.soma_tendered IS 'The dollar amount of System Open Market Account (SOMA) bids received in the auction.';

COMMENT ON COLUMN treasury.auctions_query.spread IS 'The fixed amount over the life of a floating rate note that is added to the index rate in order to determine the interest rate of the floating rate note. The spread will be determined in the auction of a new floating rate note and is expressed in tenths of a basis point (i.e., to three decimals). Additionally, the spread will be equal to the high discount margin at the time a new floating rate note is auctioned.';

COMMENT ON COLUMN treasury.auctions_query.std_int_payment_per1000 IS 'Amount of semi-annual interest paid to investors per thousand';

COMMENT ON COLUMN treasury.auctions_query.strippable IS 'Y/N field that tells investors if a security is strippable.';

COMMENT ON COLUMN treasury.auctions_query.tiin_conversion_factor_per1000 IS 'The factor that makes all interest payments stripped from this TIPS fungible.';

COMMENT ON COLUMN treasury.auctions_query.total_accepted IS 'The sum of all bids awarded for a specific security being auctioned.';

COMMENT ON COLUMN treasury.auctions_query.total_tendered IS 'The sum of all bids received for the security being auctioned.';

COMMENT ON COLUMN treasury.auctions_query.treas_retail_accepted IS 'Amount of the security being auctioned that was awarded to Treasury Retail.';

COMMENT ON COLUMN treasury.auctions_query.treas_retail_tenders_accepted IS 'Indicates if a security is available for purchase in Treasury Retail.';

COMMENT ON COLUMN treasury.auctions_query.unadj_accrued_int_per1000 IS 'The amount of accrued interest per $1,000 for TIPS before it is adjusted for inflation.';

COMMENT ON COLUMN treasury.auctions_query.unadj_price IS 'The price per $100 of the security being announced/auctioned without adjusting for inflation. Applies only to Treasury Inflation Protected Securities (TIPS).';

COMMENT ON COLUMN treasury.auctions_query.xml_filenm_announcemt IS 'The file name used for a specific announcement XML file on treasurydirect.gov.';

COMMENT ON COLUMN treasury.auctions_query.xml_filenm_comp_results IS 'The file name used for a specific competitive results XML file on treasurydirect.gov.';

COMMENT ON COLUMN treasury.auctions_query.inflation_index_security IS 'This field is an indicator if the security is a TIPS.';

COMMENT ON COLUMN treasury.auctions_query.tint_cusip_1 IS 'They are provided by the CUSIP 1 (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association.';

COMMENT ON COLUMN treasury.auctions_query.tint_cusip_2 IS 'They are provided by the CUSIP 2 (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association.';

COMMENT ON COLUMN treasury.auctions_query.pdf_filenm_spec_announcemt IS 'The file name used for a special announcement PDF on treasurydirect.gov.';

CREATE TABLE IF NOT EXISTS treasury.avg_interest_rates (
	record_date DATE,
	security_type_desc TEXT,
	security_desc TEXT,
	avg_interest_rate_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.avg_interest_rates IS 'Average Interest Rates on U.S. Treasury Securities. Each row represents the average interest rate of a type of debt for the corresponding period.';

COMMENT ON COLUMN treasury.avg_interest_rates.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.avg_interest_rates.security_type_desc IS 'Indicates whether a security type is marketable or nonmarketable. Marketable Debt includes Treasury Bills, Notes, Bonds, Floating Rate Notes, and Inflation-Protected Securities where ownership can be transferred from one person or entity to another. They can also be traded on the secondary market. Nonmarketable securities include Savings Bonds, Government Account Series, State and Local Government Series, Domestic Series and Foreign Series securities where legal ownership cannot be transferred.';

COMMENT ON COLUMN treasury.avg_interest_rates.security_desc IS 'The type of debt instrument issued to raise money needed to operate the federal government and pay off maturing obligations.';

COMMENT ON COLUMN treasury.avg_interest_rates.avg_interest_rate_amt IS 'Average Interest Rates are a calculated percentage based on the aggregate interest payments divided by the total debt. In this table the Total Marketable, Total Nonmarketable, and Total Interest-bearing Debt rates do not include the Treasury Inflation-Indexed Securities and the Treasury Floating Rate Notes.';

COMMENT ON COLUMN treasury.avg_interest_rates.src_line_nbr IS 'Indicates the row of the corresponding table where a data point can be found. This can assist in structuring the data in a similar format to the published report and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.balance_sheets (
	record_date DATE,
	stmt_fiscal_year SMALLINT,
	restmt_flag TEXT,
	account_desc TEXT,
	line_item_desc TEXT,
	position_bil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.balance_sheets IS 'Balance Sheets. Each row represents the amount in billions for the associated Line Item Description.';

COMMENT ON COLUMN treasury.balance_sheets.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.balance_sheets.stmt_fiscal_year IS 'The fiscal year of the Statement. The federal government fiscal year runs from October 1 to September 30. For restatements, the year will be the previous fiscal year compared to the record_fiscal_year.';

COMMENT ON COLUMN treasury.balance_sheets.restmt_flag IS 'Either a Y denoting that the line item is a restatement or a N denoting that the line item is the original.';

COMMENT ON COLUMN treasury.balance_sheets.account_desc IS 'Either an asset, liability, or net position. Assets included on the balance sheets are resources of the government that remain available to meet future needs. Liabilities are obligations of the government resulting from prior actions that will require financial resources. The net position is the residual difference between assets and liabilities and is the cumulative results of operations since inception.';

COMMENT ON COLUMN treasury.balance_sheets.line_item_desc IS 'Description of asset, liability, or net position.';

COMMENT ON COLUMN treasury.balance_sheets.position_bil_amt IS 'Amount associated with Line Item Description.';

COMMENT ON COLUMN treasury.balance_sheets.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.black_lung_disability_trust_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.black_lung_disability_trust_fund_expected IS 'Black Lung Disability Trust Fund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_expected.fiscal_year_expected_thous_amt IS 'Amount associated with Line Item Description Or Code. (in Thousands)';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.black_lung_disability_trust_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	line_item_desc TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.black_lung_disability_trust_fund_results IS 'Black Lung Disability Trust Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_results.line_item_desc IS 'Description of operating, budget, or other line item.';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.black_lung_disability_trust_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.buybacks_operations (
	operation_date DATE,
	operation_start_time_est TEXT,
	operation_close_time_est TEXT,
	settlement_date DATE,
	preliminary_ann_pdf TEXT,
	preliminary_ann_xml TEXT,
	final_ann_pdf TEXT,
	final_ann_xml TEXT,
	results_pdf TEXT,
	results_xml TEXT,
	special_ann_pdf TEXT,
	operation_type TEXT,
	security_type TEXT,
	maturity_bucket TEXT,
	nbr_issues_accepted BIGINT,
	total_par_amt_offered NUMERIC,
	par_amt_per_offer NUMERIC,
	max_par_amt_redeemed NUMERIC,
	max_nbr_offers BIGINT,
	nbr_issues_eligible BIGINT,
	total_par_amt_accepted NUMERIC
);

COMMENT ON TABLE treasury.buybacks_operations IS 'Buybacks Operations. Each row represents each Treasury securities buyback operation date and details.';

COMMENT ON COLUMN treasury.buybacks_operations.operation_date IS 'This is the date on which the buyback operation will be held.';

COMMENT ON COLUMN treasury.buybacks_operations.operation_start_time_est IS 'The time the buyback operation will start.';

COMMENT ON COLUMN treasury.buybacks_operations.operation_close_time_est IS 'The time the buyback operation will close.';

COMMENT ON COLUMN treasury.buybacks_operations.settlement_date IS 'The date the securities that were accepted in the buyback operation will settle.';

COMMENT ON COLUMN treasury.buybacks_operations.preliminary_ann_pdf IS 'Buyback Preliminary Announcement PDF link';

COMMENT ON COLUMN treasury.buybacks_operations.preliminary_ann_xml IS 'Buyback Preliminary Announcement XML link';

COMMENT ON COLUMN treasury.buybacks_operations.final_ann_pdf IS 'Buyback Final Announcement PDF link';

COMMENT ON COLUMN treasury.buybacks_operations.final_ann_xml IS 'Buyback Final Announcement XML link';

COMMENT ON COLUMN treasury.buybacks_operations.results_pdf IS 'Buyback Results PDF link';

COMMENT ON COLUMN treasury.buybacks_operations.results_xml IS 'Buyback Results XML link';

COMMENT ON COLUMN treasury.buybacks_operations.special_ann_pdf IS 'Buyback Special Announcement PDF link';

COMMENT ON COLUMN treasury.buybacks_operations.operation_type IS 'The type of buyback operation. Currently Liquidity Support and Cash Management are the two types of operations conducted.';

COMMENT ON COLUMN treasury.buybacks_operations.security_type IS 'The type of securities (CUSIPs) included in the buyback operations. Either Nominal Coupons or TIPS.';

COMMENT ON COLUMN treasury.buybacks_operations.maturity_bucket IS 'The range of maturities for securities (CUSIPs) included in the buyback operation (expressed in years unless otherwise noted).';

COMMENT ON COLUMN treasury.buybacks_operations.nbr_issues_accepted IS 'This is the total number of CUSIPs that offers were accepted by Treasury during the buyback operation.';

COMMENT ON COLUMN treasury.buybacks_operations.total_par_amt_offered IS 'The sum of all securities offered back to Treasury during the buyback operation.';

COMMENT ON COLUMN treasury.buybacks_operations.par_amt_per_offer IS 'The total per CUSIP number offered back to Treasury during the buyback operation.';

COMMENT ON COLUMN treasury.buybacks_operations.max_par_amt_redeemed IS 'The maximum amount redeemed during the buyback operation.';

COMMENT ON COLUMN treasury.buybacks_operations.max_nbr_offers IS 'This is the maximum number of offers that will be accepted by Treasury per Dealer per CUSIP.';

COMMENT ON COLUMN treasury.buybacks_operations.nbr_issues_eligible IS 'This is the total number of CUSIPs that were being offered by Treasury during the buyback operation.';

COMMENT ON COLUMN treasury.buybacks_operations.total_par_amt_accepted IS 'The sum of all securities accepted by Treasury during the buyback operation.';

CREATE TABLE IF NOT EXISTS treasury.buybacks_security_details (
	operation_date DATE,
	operation_start_time_est TEXT,
	cusip_nbr TEXT,
	coupon_rate_pct NUMERIC,
	maturity_date DATE,
	par_amt_accepted NUMERIC,
	weighted_avg_accepted_price NUMERIC
);

COMMENT ON TABLE treasury.buybacks_security_details IS 'Security Details. Each row represents the Treasury security details for each buyback operations date and CUSIP number.';

COMMENT ON COLUMN treasury.buybacks_security_details.operation_date IS 'This is the date on which the buyback operation will be held.';

COMMENT ON COLUMN treasury.buybacks_security_details.operation_start_time_est IS 'The time the buyback operation will start.';

COMMENT ON COLUMN treasury.buybacks_security_details.cusip_nbr IS 'A unique nine-character combination assigned to each original Treasury security issue. They are provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association.';

COMMENT ON COLUMN treasury.buybacks_security_details.coupon_rate_pct IS 'The interest rate that is paid on the security for the term of the security.';

COMMENT ON COLUMN treasury.buybacks_security_details.maturity_date IS 'This is the date on which the face value, or inflation-adjusted principal, of a security is paid to the investor. The security also stops earning interest on this date.';

COMMENT ON COLUMN treasury.buybacks_security_details.par_amt_accepted IS 'The sum per CUSIP accepted by Treasury during the buyback operation.';

COMMENT ON COLUMN treasury.buybacks_security_details.weighted_avg_accepted_price IS 'Based on all offers accepted and are rounded to three decimals.';

CREATE TABLE IF NOT EXISTS treasury.cash_balance (
	record_date DATE,
	stmt_fiscal_year SMALLINT,
	restmt_flag TEXT,
	account_desc TEXT,
	component_desc TEXT,
	line_item_desc TEXT,
	position_bil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.cash_balance IS 'Statements of Changes in Cash Balance from Budget and Other Activities. Each row represents the amount in billions for the associated line item in a given fiscal year.';

COMMENT ON COLUMN treasury.cash_balance.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.cash_balance.stmt_fiscal_year IS 'The fiscal year of the Statement. The federal government fiscal year runs from October 1 to September 30. For restatements, the year will be the previous fiscal year compared to the record_fiscal_year.';

COMMENT ON COLUMN treasury.cash_balance.restmt_flag IS 'Either a Y denoting that the line item is a restatement or a N denoting that the line item is the original.';

COMMENT ON COLUMN treasury.cash_balance.account_desc IS 'Either Cash flow from budget activities, Adjustments for non-cash outlays included in the budget, Cash flow from activities not included in the budget, or Other line item.';

COMMENT ON COLUMN treasury.cash_balance.component_desc IS 'Categorization tier below the account. Cash flow from budget activities and Other do not have a component. Adjustments for non-cash outlays included in the budget includes Non-cash flow amounts in the budget related to federal debt securities and Non-cash flow amounts in the budget related to loan financing account activity components. Cash flow from activities not included in the budget includes Cash flow from non-budget activities related to federal debt securities, Cash flow from non-budget activities related to loan financing account activity, and Cash flow from financing federal debt securities components.';

COMMENT ON COLUMN treasury.cash_balance.line_item_desc IS 'Description of Cash flow from budget activities, Adjustments for non-cash outlays included in the budget, Cash flow from activities not included in the budget, or Other line item.';

COMMENT ON COLUMN treasury.cash_balance.position_bil_amt IS 'Amount associated with the line item.';

COMMENT ON COLUMN treasury.cash_balance.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.data_act_compliance (
	record_date DATE,
	agency_bureau_indicator TEXT,
	agency_nm TEXT,
	bureau_nm TEXT,
	total_eligible_debt_amt NUMERIC,
	total_eligible_debt_cnt NUMERIC,
	eligible_debt_referred_amt NUMERIC,
	eligible_debt_referred_cnt NUMERIC,
	eligible_debt_not_referred_amt NUMERIC,
	eligible_debt_not_referred_cnt NUMERIC,
	compliance_rate_amt NUMERIC,
	compliance_rate_cnt NUMERIC,
	cfo_agency_indicator TEXT
);

COMMENT ON TABLE treasury.data_act_compliance IS '120 Day Delinquent Debt Referral Compliance Report. The line items in the report indicate the number of cases and or dollar amount of debt reported.';

COMMENT ON COLUMN treasury.data_act_compliance.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.data_act_compliance.agency_bureau_indicator IS 'Distinguishes between Agency and Bureau.';

COMMENT ON COLUMN treasury.data_act_compliance.agency_nm IS 'Indicates the Agency to which the Bureau belongs, if applicable.';

COMMENT ON COLUMN treasury.data_act_compliance.bureau_nm IS 'The name of the Bureau for which compliance rate data is presented.';

COMMENT ON COLUMN treasury.data_act_compliance.total_eligible_debt_amt IS 'Dollar value of debt required to be referred to the Treasury Offset Program by the Agency or Bureau (Part 2 section B line 1 M (amount) as reported on the Treasury Report on Receivables).';

COMMENT ON COLUMN treasury.data_act_compliance.total_eligible_debt_cnt IS 'Number of debts required to be referred to the Treasury Offset Program by the Agency or Bureau (Part 2 section B line 1 M (number) as reported on the Treasury Report on Receivables).';

COMMENT ON COLUMN treasury.data_act_compliance.eligible_debt_referred_amt IS 'Dollar value of debt referred directly to the Treasury Offset Program by the Agency or Bureau and debt referred to the Treasury Offset Program through Cross-Servicing (Part 2 section B line 1 N (amount) + Part 2 section B line 1 O (amount) as reported on the Treasury Report on Receivables).';

COMMENT ON COLUMN treasury.data_act_compliance.eligible_debt_referred_cnt IS 'Number of debts referred directly to the Treasury Offset Program by the Agency or Bureau and debt referred to the Treasury Offset Program through Cross-Servicing (Part 2 section B line 1 N (number) + Part 2 section B line 1 O (number) as reported on the Treasury Report on Receivables).';

COMMENT ON COLUMN treasury.data_act_compliance.eligible_debt_not_referred_amt IS 'Dollar value of debt required to be referred to the Treasury Offset Program by the Agency or Bureau that has not yet been referred (Part 2 section B line 1 P (amount) as reported on the Treasury Report on Receivables).';

COMMENT ON COLUMN treasury.data_act_compliance.eligible_debt_not_referred_cnt IS 'Number of debts required to be referred to the Treasury Offset Program by the Agency or Bureau that has not yet been referred (Part 2 section B line 1 P (number) as reported on the Treasury Report on Receivables).';

COMMENT ON COLUMN treasury.data_act_compliance.compliance_rate_amt IS 'The dollar value of debt referred directly to the Treasury Offset Program by the Agency or Bureau and the debt referred to the Treasury Offset Program through Cross-Servicing for the Agency or Bureau divided by the dollar value of debt required to be referred to the Treasury Offset Program by the Agency or Bureau. (CALCULATION: Part 2 section B line 1 N (amount) + Part 2 section B line 1 O (amount) / Part 2 section B line 1 M (amount)).';

COMMENT ON COLUMN treasury.data_act_compliance.compliance_rate_cnt IS 'The number of debts referred directly to the Treasury Offset Program by the Agency or Bureau and the number of debts referred to the Treasury Offset Program through Cross-Servicing for the Agency or Bureau divided by the number of debts required to be referred to the Treasury Offset Program by the Agency or Bureau. (CALCULATION: Part 2 section B line 1 N (number) + Part 2 section B line 1 O (number) / Part 2 section B line 1 M (number)).';

COMMENT ON COLUMN treasury.data_act_compliance.cfo_agency_indicator IS 'Indicates if the Agency is a CFO Agency.';

CREATE TABLE IF NOT EXISTS treasury.debt_outstanding (
	record_date DATE,
	debt_outstanding_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.debt_outstanding IS 'Historical Debt Outstanding. Each row represents the date and amount of total debt outstanding as of each fiscal year end.';

COMMENT ON COLUMN treasury.debt_outstanding.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.debt_outstanding.debt_outstanding_amt IS 'The Total Debt Outstanding represents the face amount or principal amount of marketable and non-marketable securities currently outstanding. Total debt outstanding is expressed as of fiscal year end.';

COMMENT ON COLUMN treasury.debt_outstanding.src_line_nbr IS 'Indicates the row of the corresponding table where a data point can be found. This can assist in structuring the data in a similar format to the published report and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.debt_subject_to_limit (
	record_date DATE,
	debt_catg TEXT,
	debt_catg_desc TEXT,
	close_today_bal NUMERIC,
	open_today_bal NUMERIC,
	open_month_bal NUMERIC,
	open_fiscal_year_bal NUMERIC,
	table_nbr TEXT,
	table_nm TEXT,
	sub_table_name TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.debt_subject_to_limit IS 'Debt Subject to Limit. Each row represents the closing balance of debt subject to the limit for today and opening balances for record_date, month, and fiscal year.';

COMMENT ON COLUMN treasury.debt_subject_to_limit.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.debt_subject_to_limit.debt_catg IS 'Tier one of a two-tier hierarchy for capturing cash basis adjustments of various debt types. Debt Held by the Public represents All federal debt held by individuals, corporations, state or local governments, Federal Reserve Bank, foreign governments, and other entities outside the United States Government less Federal Financing Bank securities. Debt Not Subject to Limit represents debt consisting of Unamortized Discount on Treasury Bills and Zero Coupon Treasury Bonds, Other Debt (old debt issued before 1917 and old currency called United States Notes), Debt held by the Federal Financing Bank and Guaranteed Debt of Government Agencies. Other Debt Not Subject to Limit includes United States Notes, National and Federal Reserve Bank Notes assumed by the United States on Deposit of lawful money for their retirement, Silver Certificates (Act of June 24 1967), and other securities. Debt Subject to Limit represents the Total Public Debt Outstanding adjusted for Unamortized Discount on Treasury Bills and Zero Coupon Treasury Bonds, Other Debt (old debt issued before 1917 and old currency called United States Notes), Debt held by the Federal Financing Bank and Guaranteed Debt of Government Agencies. Intragovernmental Holdings is Federal debt owed by the federal government to itself. Most of this debt is held by trust funds, such as Social Security and Medicare. Statutory Debt Limit is the legal maximum on the total amount of national debt the U.S. government is allowed to incur and often referred to as the debt ceiling.';

COMMENT ON COLUMN treasury.debt_subject_to_limit.debt_catg_desc IS 'Tier two of a two-tier hierarchy for capturing cash basis adjustments of various debt types. This field only contains non-null values for records with a debt category of Debt Not Subject to Limit and Other Debt Subject to Limit. For records with null values the debt category value can be used as a substitute. Federal Financing Bank is a government corporation and instrumentality of the United States, established in 1973 under the supervision of the Treasury with the primary mission to centralize and reduce the borrowing costs of federal and federally-assisted agencies, ensuring that government debt does not disrupt private financial markets. Guaranteed Debt of Federal Agencies represents debentures issued (series MM) by FHA that are redeemable with 3 months'' notification. Hope Bonds represent the HOPE for Homeowners (H4H) Program which was created by Congress to help those at risk of default and foreclosure to refinance into more affordable, sustainable loans. Repo Investment or Repurchase Agreement represents an agreement whereby the transferor, a repo party, transfers a security to a transferee, a repo counterparty, in exchange for cash and concurrently agrees to reacquire that security at a future date for an amount equal to the cash exchanged plus a stipulated interest factor. In most cases, the securities do not change hands and the buyer does not have the right to sell them. Repurchase agreements are treated as collateralized loans instead of transactions in the instrument. Unamortized Discount represents the discount adjustment on Treasury bills and zero-coupon bonds.';

COMMENT ON COLUMN treasury.debt_subject_to_limit.close_today_bal IS 'The closing balance at the end of business for the day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.debt_subject_to_limit.open_today_bal IS 'The opening balance at the start of business for the day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.debt_subject_to_limit.open_month_bal IS 'The opening balance at the start of business on the first day of the month. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.debt_subject_to_limit.open_fiscal_year_bal IS 'The opening balance at the start of business on the first day of the fiscal year. The federal government''s fiscal year starts October 1 and ends September 30. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.debt_subject_to_limit.table_nbr IS 'The corresponding table number in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.debt_subject_to_limit.table_nm IS 'The name of the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.debt_subject_to_limit.sub_table_name IS 'Additional detail about the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.debt_subject_to_limit.src_line_nbr IS 'Indicates the row of the corresponding table on the Daily Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Daily Treasury Statement and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.debt_to_penny (
	record_date DATE,
	debt_held_public_amt NUMERIC,
	intragov_hold_amt NUMERIC,
	tot_pub_debt_out_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.debt_to_penny IS 'Debt to the Penny. Each row represents a specific day''s Total Debt Outstanding as well as its makeup between Intragovernmental Holdings and Debt Held by the Public.';

COMMENT ON COLUMN treasury.debt_to_penny.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.debt_to_penny.debt_held_public_amt IS 'All federal debt held by individuals, corporations, state or local governments, Federal Reserve Banks, foreign governments, and other entities outside the United States Government less Federal Financing Bank (FFB) securities. Debt held by the public is composed of Treasury Bills, Notes, Bonds, Treasury Inflation-Protected Securities (TIPS), Floating Rate Notes (FRNs), Domestic Series, Foreign Series, State and Local Government Series (SLGS), United States Savings Securities, and a portion of Government Account Series (GAS) securities.';

COMMENT ON COLUMN treasury.debt_to_penny.intragov_hold_amt IS 'Government Account Series (GAS) securities held by Government trust funds, revolving funds, and special funds; and Federal Financing Bank (FFB) securities.';

COMMENT ON COLUMN treasury.debt_to_penny.tot_pub_debt_out_amt IS 'Total of intragovernmental holdings and debt held by the public.';

COMMENT ON COLUMN treasury.debt_to_penny.src_line_nbr IS 'Indicates the row of the corresponding table where a data point can be found. This can assist in structuring the data in a similar format to the published report and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.deposits_withdrawals_operating_cash (
	record_date DATE,
	account_type TEXT,
	transaction_type TEXT,
	transaction_catg TEXT,
	transaction_catg_desc TEXT,
	transaction_today_amt NUMERIC,
	transaction_mtd_amt NUMERIC,
	transaction_fytd_amt NUMERIC,
	table_nbr TEXT,
	table_nm TEXT,
	src_line_nbr BIGINT
);

CREATE INDEX IF NOT EXISTS deposits_withdrawals_operating_cash_record_date_idx ON treasury.deposits_withdrawals_operating_cash (record_date);

COMMENT ON TABLE treasury.deposits_withdrawals_operating_cash IS 'Deposits and Withdrawals of Operating Cash. Each row represents the amount of deposits and/or withdrawals for the record_date, month-to-date, and year-to-date.';

COMMENT ON COLUMN treasury.deposits_withdrawals_operating_cash.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.deposits_withdrawals_operating_cash.account_type IS 'The type of account with operating cash transactions. Federal Reserve Account represents the total amount that was withdrawn from the Federal Reserve Account for the day. Short-Term Cash Investments represent an investment of excess cash for a short amount of time to earn interest.';

COMMENT ON COLUMN treasury.deposits_withdrawals_operating_cash.transaction_type IS 'Indicates whether the transaction amount represents deposits or withdrawals.';

COMMENT ON COLUMN treasury.deposits_withdrawals_operating_cash.transaction_catg IS 'Tier one of a two-tier hierarchy for capturing operating cash transactions for various types of account.';

COMMENT ON COLUMN treasury.deposits_withdrawals_operating_cash.transaction_catg_desc IS 'Tier two of a two-tier hierarchy for capturing operating cash transactions for various types of account. Null values contained within this field are due to DTS structure changes which occurred in October 2024. Prior to October 2024, this field only contained non-null values for records with a transaction category of Deposits by States, Other Deposits, and Other Withdrawals.';

COMMENT ON COLUMN treasury.deposits_withdrawals_operating_cash.transaction_today_amt IS 'The total value of operating cash deposits or withdrawals for the day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.deposits_withdrawals_operating_cash.transaction_mtd_amt IS 'The month to date value of operating cash deposits or withdrawals for the month. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.deposits_withdrawals_operating_cash.transaction_fytd_amt IS 'The fiscal year to date value of operating cash deposits or withdrawals for the fiscal year. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.deposits_withdrawals_operating_cash.table_nbr IS 'The corresponding table number in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.deposits_withdrawals_operating_cash.table_nm IS 'The name of the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.deposits_withdrawals_operating_cash.src_line_nbr IS 'Indicates the row of the corresponding table on the Daily Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Daily Treasury Statement and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.esf1_balances (
	record_date DATE,
	report_date DATE,
	classification_desc TEXT,
	activity_thous_amt NUMERIC,
	balance_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.esf1_balances IS 'ESF-1 - Balances. Each row represents the asset, liability, or net position activity and balance amount for each line item classification.';

COMMENT ON COLUMN treasury.esf1_balances.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.esf1_balances.report_date IS 'The date reflective of when exchange stabilization fund amounts were reported.';

COMMENT ON COLUMN treasury.esf1_balances.classification_desc IS 'The classification description associated with the line item.';

COMMENT ON COLUMN treasury.esf1_balances.activity_thous_amt IS 'The activity amount since the last report date in thousands of dollars.';

COMMENT ON COLUMN treasury.esf1_balances.balance_thous_amt IS 'The balance amount of the report date in thousands of dollars.';

COMMENT ON COLUMN treasury.esf1_balances.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.esf2_statement_net_cost (
	record_date DATE,
	report_date DATE,
	classification_desc TEXT,
	current_quarter_thous_amt NUMERIC,
	fytd_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.esf2_statement_net_cost IS 'ESF-2 - Statement of Net Cost. Each row represents the cost or revenue current quarter and fiscal year to date amounts for each line item classification.';

COMMENT ON COLUMN treasury.esf2_statement_net_cost.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.esf2_statement_net_cost.report_date IS 'The date reflective of when exchange stabilization fund amounts were reported.';

COMMENT ON COLUMN treasury.esf2_statement_net_cost.classification_desc IS 'The classification description associated with the line item.';

COMMENT ON COLUMN treasury.esf2_statement_net_cost.current_quarter_thous_amt IS 'The current quarter amount in thousands of dollars.';

COMMENT ON COLUMN treasury.esf2_statement_net_cost.fytd_thous_amt IS 'The fiscal year to date amount in thousands of dollars.';

COMMENT ON COLUMN treasury.esf2_statement_net_cost.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.fbp_balances (
	record_date DATE,
	account_nbr TEXT,
	account_desc TEXT,
	security_nbr TEXT,
	segment_desc TEXT,
	loans_receivable_amt NUMERIC,
	interest_receivable_amt NUMERIC,
	capitalized_int_receivable_amt NUMERIC,
	amortization_amt NUMERIC,
	maturity_date DATE,
	interest_rate_pct NUMERIC,
	sort_order_primary BIGINT,
	sort_order_secondary BIGINT
);

CREATE INDEX IF NOT EXISTS fbp_balances_record_date_idx ON treasury.fbp_balances (record_date);

COMMENT ON TABLE treasury.fbp_balances IS 'Balances. Each row represents a loan, which is represented by a unique Security Number.';

COMMENT ON COLUMN treasury.fbp_balances.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.fbp_balances.account_nbr IS 'Treasury Account Symbol that combines agency and account codes into a unique identifier for each account.';

COMMENT ON COLUMN treasury.fbp_balances.account_desc IS 'Name of the borrowing agency''s expenditure account identified by the account number.';

COMMENT ON COLUMN treasury.fbp_balances.security_nbr IS 'Unique identifier for each individual loan within the specified account portfolio.';

COMMENT ON COLUMN treasury.fbp_balances.segment_desc IS 'Generally a sub-cohort, but may be a particular obligation, advance, or other subcategorization of securities within an account.';

COMMENT ON COLUMN treasury.fbp_balances.loans_receivable_amt IS 'The outstanding amount of the loan receivable.';

COMMENT ON COLUMN treasury.fbp_balances.interest_receivable_amt IS 'The accrued interest receivable amount of the loan.';

COMMENT ON COLUMN treasury.fbp_balances.capitalized_int_receivable_amt IS 'The outstanding amount of the capitalized interest receivable.';

COMMENT ON COLUMN treasury.fbp_balances.amortization_amt IS 'The outstanding amount of Zero-Coupon Bond loan amortization (Black Lung Disability Trust Fund).';

COMMENT ON COLUMN treasury.fbp_balances.maturity_date IS 'The date on which the principal of a security becomes due, and the security stops earning interest.';

COMMENT ON COLUMN treasury.fbp_balances.interest_rate_pct IS 'The interest rate on the loan.';

COMMENT ON COLUMN treasury.fbp_balances.sort_order_primary IS 'A generic number utilized for sorting. This is the primary sort order field based on segment.';

COMMENT ON COLUMN treasury.fbp_balances.sort_order_secondary IS 'A generic number utilized for sorting. This is the secondary sort order field based on the segment.';

CREATE TABLE IF NOT EXISTS treasury.fbp_future_dated_transactions (
	record_date DATE,
	account_nbr TEXT,
	account_desc TEXT,
	security_nbr TEXT,
	segment_desc TEXT,
	loans_receivable_amt NUMERIC,
	interest_receivable_amt NUMERIC,
	capitalized_int_receivable_amt NUMERIC,
	amortization_amt NUMERIC,
	effective_date DATE,
	settle_date DATE,
	transaction_cd TEXT,
	memo_nbr TEXT,
	sort_order_primary BIGINT,
	sort_order_secondary BIGINT
);

COMMENT ON TABLE treasury.fbp_future_dated_transactions IS 'Future-Dated Transactions. Each row represents a loan, which is represented by a unique Security Number.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.account_nbr IS 'Treasury Account Symbol that combines agency and account codes into a unique identifier for each account.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.account_desc IS 'Name of the borrowing agency''s expenditure account identified by the account number.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.security_nbr IS 'Unique identifier for each individual loan within the specified account portfolio.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.segment_desc IS 'Generally a sub-cohort, but may be a particular obligation, advance, or other subcategorization of securities within an account.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.loans_receivable_amt IS 'The outstanding amount of the loan receivable.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.interest_receivable_amt IS 'The accrued interest receivable amount of the loan.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.capitalized_int_receivable_amt IS 'The outstanding amount of the capitalized interest receivable.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.amortization_amt IS 'The outstanding amount of Zero-Coupon Bond loan amortization (Black Lung Disability Trust Fund).';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.effective_date IS 'The calendar date a transaction is or was effective.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.settle_date IS 'The calendar date a transaction was or will be settled.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.transaction_cd IS 'A code representing and differentiating transaction types.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.memo_nbr IS 'A systematically assigned reference number unique to each transaction within an account.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.sort_order_primary IS 'A generic number utilized for sorting. This is the primary sort order field based on segment.';

COMMENT ON COLUMN treasury.fbp_future_dated_transactions.sort_order_secondary IS 'A generic number utilized for sorting. This is the secondary sort order field based on the segment.';

CREATE TABLE IF NOT EXISTS treasury.fbp_gl_borrowing_balances (
	record_date DATE,
	account_cd TEXT,
	dept_cd TEXT,
	loans_receivable_amt NUMERIC,
	capitalized_int_receivable_amt NUMERIC,
	interest_receivable_amt NUMERIC,
	interest_revenue_amt NUMERIC,
	gain_amt NUMERIC,
	loss_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.fbp_gl_borrowing_balances IS 'Summary General Ledger Borrowing Balances. Each row represents the Treasury Loans Receivable, Capitalized Interest Receivable, Interest Receivable, Interest Revenue, Gain, and Loss balances associated with every corresponding borrowing agency expenditure Treasury Account Symbol. Please note that there are grand total rows included.';

COMMENT ON COLUMN treasury.fbp_gl_borrowing_balances.record_date IS 'The date for which the data was published.';

COMMENT ON COLUMN treasury.fbp_gl_borrowing_balances.account_cd IS 'The 2-digit Agency Identifier followed by the 4-digit Main Account Code of the applicable borrowing agency account.';

COMMENT ON COLUMN treasury.fbp_gl_borrowing_balances.dept_cd IS 'The 3-digit Agency Identifier of the applicable borrowing agency.';

COMMENT ON COLUMN treasury.fbp_gl_borrowing_balances.loans_receivable_amt IS 'Fiscal Service''s Loans Receivable Balances.';

COMMENT ON COLUMN treasury.fbp_gl_borrowing_balances.capitalized_int_receivable_amt IS 'Fiscal Service''s Capitalized Interest Receivable Balances.';

COMMENT ON COLUMN treasury.fbp_gl_borrowing_balances.interest_receivable_amt IS 'Fiscal Service''s Interest Receivable Balances.';

COMMENT ON COLUMN treasury.fbp_gl_borrowing_balances.interest_revenue_amt IS 'Fiscal Service''s Interest Revenue Balances.';

COMMENT ON COLUMN treasury.fbp_gl_borrowing_balances.gain_amt IS 'Fiscal Service''s Gain Balances.';

COMMENT ON COLUMN treasury.fbp_gl_borrowing_balances.loss_amt IS 'Fiscal Service''s Loss Balances.';

COMMENT ON COLUMN treasury.fbp_gl_borrowing_balances.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.fbp_gl_repay_advance_balances (
	record_date DATE,
	account_cd TEXT,
	dept_cd TEXT,
	loans_receivable_amt NUMERIC,
	capitalized_int_receivable_amt NUMERIC,
	interest_receivable_amt NUMERIC,
	interest_revenue_amt NUMERIC,
	gain_amt NUMERIC,
	loss_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.fbp_gl_repay_advance_balances IS 'Summary General Ledger Repayable Advance Balances. Each row represents the Treasury Loans Receivable, Capitalized Interest Receivable, Interest Receivable, Interest Revenue, Gain, and Loss balances associated with every corresponding borrowing agency expenditure Treasury Account Symbol. Please note that there are grand total rows included.';

COMMENT ON COLUMN treasury.fbp_gl_repay_advance_balances.record_date IS 'The date for which the data was published.';

COMMENT ON COLUMN treasury.fbp_gl_repay_advance_balances.account_cd IS 'The 2-digit Agency Identifier followed by the 4-digit Main Account Code of the applicable repayable advance agency account.';

COMMENT ON COLUMN treasury.fbp_gl_repay_advance_balances.dept_cd IS 'The 3-digit Agency Identifier of the applicable repayable advance agency.';

COMMENT ON COLUMN treasury.fbp_gl_repay_advance_balances.loans_receivable_amt IS 'Fiscal Service''s Loans Receivable Balances.';

COMMENT ON COLUMN treasury.fbp_gl_repay_advance_balances.capitalized_int_receivable_amt IS 'Fiscal Service''s Capitalized Interest Receivable Balances.';

COMMENT ON COLUMN treasury.fbp_gl_repay_advance_balances.interest_receivable_amt IS 'Fiscal Service''s Interest Receivable Balances.';

COMMENT ON COLUMN treasury.fbp_gl_repay_advance_balances.interest_revenue_amt IS 'Fiscal Service''s Interest Revenue Balances.';

COMMENT ON COLUMN treasury.fbp_gl_repay_advance_balances.gain_amt IS 'Fiscal Service''s Gain Balances.';

COMMENT ON COLUMN treasury.fbp_gl_repay_advance_balances.loss_amt IS 'Fiscal Service''s Loss Balances.';

COMMENT ON COLUMN treasury.fbp_gl_repay_advance_balances.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.fcp1_weekly_report_major_market_participants (
	record_date DATE,
	foreign_currency_desc TEXT,
	foreign_currency_denom TEXT,
	report_date DATE,
	spot_fwd_future_purch_amt NUMERIC,
	spot_fwd_future_sold_amt NUMERIC,
	net_options_positions_amt NUMERIC,
	exchange_rate NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.fcp1_weekly_report_major_market_participants IS 'FCP-1 - Weekly Report of Major Market Participants. Each row represents the positions in derivative instruments amounts and the exchange rate for the associated foreign currency and weekly report date.';

COMMENT ON COLUMN treasury.fcp1_weekly_report_major_market_participants.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.fcp1_weekly_report_major_market_participants.foreign_currency_desc IS 'The foreign currency reported.';

COMMENT ON COLUMN treasury.fcp1_weekly_report_major_market_participants.foreign_currency_denom IS 'The denomination of foreign currency amounts reported.';

COMMENT ON COLUMN treasury.fcp1_weekly_report_major_market_participants.report_date IS 'The date reflective of when foreign currency position amounts were reported.';

COMMENT ON COLUMN treasury.fcp1_weekly_report_major_market_participants.spot_fwd_future_purch_amt IS 'The amount of spot forward and future contracts purchased in foreign currency.';

COMMENT ON COLUMN treasury.fcp1_weekly_report_major_market_participants.spot_fwd_future_sold_amt IS 'The amount of spot forward and future contracts sold in foreign currency.';

COMMENT ON COLUMN treasury.fcp1_weekly_report_major_market_participants.net_options_positions_amt IS 'The amount of net options positions in foreign currency. This is the estimate of the relationship between the option value and an equivalent currency hedge.';

COMMENT ON COLUMN treasury.fcp1_weekly_report_major_market_participants.exchange_rate IS 'The exchange rate of foreign currency to U.S. dollar.';

COMMENT ON COLUMN treasury.fcp1_weekly_report_major_market_participants.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.fcp2_monthly_report_major_market_participants (
	record_date DATE,
	foreign_currency_desc TEXT,
	foreign_currency_denom TEXT,
	report_date DATE,
	spot_fwd_future_purch_amt NUMERIC,
	spot_fwd_future_sold_amt NUMERIC,
	assets_amt NUMERIC,
	liabilities_amt NUMERIC,
	call_options_bought_amt NUMERIC,
	call_options_written_amt NUMERIC,
	put_options_bought_amt NUMERIC,
	put_options_written_amt NUMERIC,
	options_net_delta_amt NUMERIC,
	exchange_rate NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.fcp2_monthly_report_major_market_participants IS 'FCP-2 - Monthly Report of Major Market Participants. Each row represents the positions in derivative instruments amounts and the exchange rate for the associated foreign currency and monthly report date.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.foreign_currency_desc IS 'The foreign currency reported.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.foreign_currency_denom IS 'The denomination of foreign currency amounts reported.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.report_date IS 'The date reflective of when foreign currency position amounts were reported.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.spot_fwd_future_purch_amt IS 'The amount of spot forward and future contracts purchased in foreign currency.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.spot_fwd_future_sold_amt IS 'The amount of spot forward and future contracts sold in foreign currency.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.assets_amt IS 'The amount of foreign currency assets in foreign currency.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.liabilities_amt IS 'The amount of foreign currency liabilities in foreign currency.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.call_options_bought_amt IS 'The amount of call options bought in foreign currency.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.call_options_written_amt IS 'The amount of call options written in foreign currency.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.put_options_bought_amt IS 'The amount of put options bought in foreign currency.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.put_options_written_amt IS 'The amount of put options written in foreign currency.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.options_net_delta_amt IS 'The amount of net options positions in foreign currency. This is the estimate of the relationship between the option value and an equivalent currency hedge.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.exchange_rate IS 'The exchange rate of foreign currency to U.S. dollar.';

COMMENT ON COLUMN treasury.fcp2_monthly_report_major_market_participants.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.fcp3_quarterly_report_large_market_participants (
	record_date DATE,
	foreign_currency_desc TEXT,
	foreign_currency_denom TEXT,
	report_date DATE,
	spot_fwd_future_purch_amt NUMERIC,
	spot_fwd_future_sold_amt NUMERIC,
	assets_amt NUMERIC,
	liabilities_amt NUMERIC,
	call_options_bought_amt NUMERIC,
	call_options_written_amt NUMERIC,
	put_options_bought_amt NUMERIC,
	put_options_written_amt NUMERIC,
	options_net_delta_amt NUMERIC,
	exchange_rate NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.fcp3_quarterly_report_large_market_participants IS 'FCP-3 - Quarterly Report of Large Market Participants. Each row represents the positions in derivative instruments amounts and the exchange rate for the associated foreign currency and quarterly report date.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.foreign_currency_desc IS 'The foreign currency reported.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.foreign_currency_denom IS 'The denomination of foreign currency amounts reported.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.report_date IS 'The date reflective of when foreign currency position amounts were reported.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.spot_fwd_future_purch_amt IS 'The amount of spot forward and future contracts purchased in foreign currency.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.spot_fwd_future_sold_amt IS 'The amount of spot forward and future contracts sold in foreign currency.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.assets_amt IS 'The amount of foreign currency assets in foreign currency.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.liabilities_amt IS 'The amount of foreign currency liabilities in foreign currency.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.call_options_bought_amt IS 'The amount of call options bought in foreign currency.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.call_options_written_amt IS 'The amount of call options written in foreign currency.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.put_options_bought_amt IS 'The amount of put options bought in foreign currency.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.put_options_written_amt IS 'The amount of put options written in foreign currency.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.options_net_delta_amt IS 'The amount of net options positions in foreign currency. This is the estimate of the relationship between the option value and an equivalent currency hedge.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.exchange_rate IS 'The exchange rate of foreign currency to U.S. dollar.';

COMMENT ON COLUMN treasury.fcp3_quarterly_report_large_market_participants.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.federal_maturity_rates (
	record_date DATE,
	one_year_or_less NUMERIC,
	between_1_and_5_years NUMERIC,
	between_5_and_10_years NUMERIC,
	between_10_and_20_years NUMERIC,
	twenty_years_or_greater NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.federal_maturity_rates IS 'Federal Credit Similar Maturity Rates. Each row represents the annual rates for fixed-rate Treasury securities with maturities of less than or equal to 1 year, between 1 and 5 years, greater than or equal to 5 and less than 10 years, greater than or equal to 10 and less than 20 years, and greater than or equal to 20 years.';

COMMENT ON COLUMN treasury.federal_maturity_rates.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.federal_maturity_rates.one_year_or_less IS 'The annual rate for maturities less than or equal to 1 year.';

COMMENT ON COLUMN treasury.federal_maturity_rates.between_1_and_5_years IS 'The annual rate for maturities greater than 1 year and less than 5 years.';

COMMENT ON COLUMN treasury.federal_maturity_rates.between_5_and_10_years IS 'The annual rate for maturities greater than or equal to 5 years and less than 10 years.';

COMMENT ON COLUMN treasury.federal_maturity_rates.between_10_and_20_years IS 'The annual rate for maturities greater than or equal to 10 years and less than 20 years.';

COMMENT ON COLUMN treasury.federal_maturity_rates.twenty_years_or_greater IS 'The annual rate for maturities greater than or equal to 20 years.';

COMMENT ON COLUMN treasury.federal_maturity_rates.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.federal_tax_deposits (
	record_date DATE,
	tax_deposit_type TEXT,
	tax_deposit_type_desc TEXT,
	tax_deposit_today_amt NUMERIC,
	tax_deposit_mtd_amt NUMERIC,
	tax_deposit_fytd_amt NUMERIC,
	table_nbr TEXT,
	table_nm TEXT,
	sub_table_name TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.federal_tax_deposits IS 'Federal Tax Deposits. Each row represents the amount of federal tax deposits for record_date, month-to-date, and year-to-date.';

COMMENT ON COLUMN treasury.federal_tax_deposits.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.federal_tax_deposits.tax_deposit_type IS 'Tier one of a two-tier hierarchy for capturing federal tax deposits from various sources. Cash Federal Tax Deposits - Direct represents that taxpayers remit payment(s) with their returns. Cash Federal Tax Deposits - Through Depositaries represents that taxpayers do not make payments directly to the IRS. Taxpayers that have a deposit requirement (such as employment tax, excise tax, and corporate income tax) are required to pay electronically through Electronic Funds Transfer. Corporation Income Taxes represents corporate income tax collected, as well as unrelated business income tax collected from tax-exempt organizations. Unrelated business income tax refers to an activity engaged in by a tax-exempt organization that is not related to the tax-exempt purpose of the organization (e.g., charitable, educational, etc.). Estate and Gift Taxes & Misc IRS Rcpts represents taxes paid on the transfer of a gift or an estate during life or at death. Excise Taxes represents taxes that are paid when purchases are made on specific goods. Federal Unemployment Taxes represents the taxes that are paid to collect revenue that is then allocated to state unemployment agencies to pay to unemployed workers who are eligible. Most employers pay both a Federal and a state unemployment tax. Individual Income Taxes represent collections made in conjunction with individual income tax returns. Inter-agency Transfers represents transfers between federal agencies that involves two or more different appropriations, funds, or receipt accounts. Railroad Retirement Taxes represents taxes that are paid to fund railroad worker retirement benefits. The Treasury Tax and Loan Program (TT&L) which was suspended by Treasury in November 2008. This term refers to the investment of excess operating funds with participating financial institutions with a predetermined rate resulting from a bidding process for a predetermined period of time. Withheld Income and Employment Taxes represents individual taxes that come in electronically through the Electronic Federal Tax Payment System (EFTPS).';

COMMENT ON COLUMN treasury.federal_tax_deposits.tax_deposit_type_desc IS 'Tier two of a two-tier hierarchy for capturing federal tax deposits from various sources. This field only contains non-null values for records with a federal tax deposit type of Cash Federal Tax Deposits and These Receipts Were Deposited In. For records with null values the federal tax deposit type value can be used as a substitute.';

COMMENT ON COLUMN treasury.federal_tax_deposits.tax_deposit_today_amt IS 'The total value of federal tax deposits for the day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.federal_tax_deposits.tax_deposit_mtd_amt IS 'The month to date value of federal tax deposits for the month. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.federal_tax_deposits.tax_deposit_fytd_amt IS 'The fiscal year to date value of federal tax deposits for the fiscal year. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.federal_tax_deposits.table_nbr IS 'The corresponding table number in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.federal_tax_deposits.table_nm IS 'The name of the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.federal_tax_deposits.sub_table_name IS 'Additional detail about the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.federal_tax_deposits.src_line_nbr IS 'Indicates the row of the corresponding table on the Daily Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Daily Treasury Statement and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.ffo5_internal_revenue_by_state (
	record_date DATE,
	revenue_fiscal_year DATE,
	state_nm TEXT,
	total_rev_collect_thous_amt NUMERIC,
	business_income_tax_thous_amt NUMERIC,
	total_indv_tax_thous_amt NUMERIC,
	withheld_fica_thous_amt NUMERIC,
	not_withheld_seca_thous_amt NUMERIC,
	unemployment_ins_tax_thous_amt NUMERIC,
	railroad_retire_tax_thous_amt NUMERIC,
	estate_trust_tax_thous_amt NUMERIC,
	estate_tax_thous_amt NUMERIC,
	gift_tax_thous_amt NUMERIC,
	excise_tax_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.ffo5_internal_revenue_by_state IS 'FFO-5 - Internal Revenue Receipts by State. Each row represents internal revenue receipts by state within each tax category.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.revenue_fiscal_year IS 'The fiscal year of the collection of revenue.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.state_nm IS 'The name of the state where revenue was collected.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.total_rev_collect_thous_amt IS 'The total amount of internal revenue collections. Gross collections include penalties and interest in addition to taxes in thousands of dollars.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.business_income_tax_thous_amt IS 'The amount of business income taxes collected in thousands of dollars. Includes taxes on corporation income.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.total_indv_tax_thous_amt IS 'The total amount of individual income taxes, employment taxes, and estate and trust income taxes in thousands of dollars.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.withheld_fica_thous_amt IS 'The amount of individual income taxes withheld and FICA taxes in thousands of dollars.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.not_withheld_seca_thous_amt IS 'The amount of individual income taxes not withheld and SECA taxes in thousands of dollars.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.unemployment_ins_tax_thous_amt IS 'The amount of unemplyment insurance taxes in thousands of dollars.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.railroad_retire_tax_thous_amt IS 'The amount of railroad retirement taxes in thousands of dollars.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.estate_trust_tax_thous_amt IS 'The amount of estate and trust income taxes in thousands of dollars. Includes collections of estimated estate and trust income taxes and payments made in conjunction with estate and trust tax return filings.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.estate_tax_thous_amt IS 'The amount of estate taxes in thousands of dollars.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.gift_tax_thous_amt IS 'The amount of gift taxes in thousands of dollars.';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.excise_tax_thous_amt IS 'The amount of excise taxes in thousands of dollars. Excludes excise taxes collected by U.S. Customs and Border Protection and the Alcohol and Tobacco Tax and Trade Bureau';

COMMENT ON COLUMN treasury.ffo5_internal_revenue_by_state.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.ffo6_customs_border_protection_collections (
	record_date DATE,
	collection_fiscal_year DATE,
	district_nm TEXT,
	port_nm TEXT,
	port_cd TEXT,
	collection_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.ffo6_customs_border_protection_collections IS 'FFO-6 - Customs and Border Protection Collection of Duties, Taxes, and Fees by Districts and Ports. Each row represents the customs collection of duties, taxes, and fees categorized by districts and ports.';

COMMENT ON COLUMN treasury.ffo6_customs_border_protection_collections.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.ffo6_customs_border_protection_collections.collection_fiscal_year IS 'The fiscal year of the collection of duties, taxes, and fees.';

COMMENT ON COLUMN treasury.ffo6_customs_border_protection_collections.district_nm IS 'The name of the district of collection. Denoted by the city name followed by the state name.';

COMMENT ON COLUMN treasury.ffo6_customs_border_protection_collections.port_nm IS 'The name of the port of collection. Denoted by the city name or airport followed by the state abbreviation.';

COMMENT ON COLUMN treasury.ffo6_customs_border_protection_collections.port_cd IS 'The code of the port of collection.';

COMMENT ON COLUMN treasury.ffo6_customs_border_protection_collections.collection_amt IS 'The collection amount reported.';

COMMENT ON COLUMN treasury.ffo6_customs_border_protection_collections.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.fip_principal_outstanding_table1 (
	record_date DATE,
	account_nbr TEXT,
	account_nm TEXT,
	security_desc TEXT,
	shares_per_par NUMERIC,
	src_line_nbr BIGINT
);

CREATE INDEX IF NOT EXISTS fip_principal_outstanding_table1_record_date_idx ON treasury.fip_principal_outstanding_table1 (record_date);

COMMENT ON TABLE treasury.fip_principal_outstanding_table1 IS 'Principal Outstanding. Each line item represents a single line item description''s amount for a specific account number.';

COMMENT ON COLUMN treasury.fip_principal_outstanding_table1.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.fip_principal_outstanding_table1.account_nbr IS 'The account number.';

COMMENT ON COLUMN treasury.fip_principal_outstanding_table1.account_nm IS 'The account name associated with the account number.';

COMMENT ON COLUMN treasury.fip_principal_outstanding_table1.security_desc IS 'The type of security issued, including the interest rate and redemption date, when applicable.';

COMMENT ON COLUMN treasury.fip_principal_outstanding_table1.shares_per_par IS 'The amount associated with the transaction.';

COMMENT ON COLUMN treasury.fip_principal_outstanding_table1.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.fip_principal_outstanding_table2 (
	record_date DATE,
	fed_indicator TEXT,
	account_nbr TEXT,
	account_desc TEXT,
	inflation_comp_accrued NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.fip_principal_outstanding_table2 IS 'Total Outstanding Inflation Compensation. Each line represents the inflation compensation (accrued) total for specific accounts for certain fed indicators.';

COMMENT ON COLUMN treasury.fip_principal_outstanding_table2.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.fip_principal_outstanding_table2.fed_indicator IS 'Denotes whether the account is a federal or non federal.';

COMMENT ON COLUMN treasury.fip_principal_outstanding_table2.account_nbr IS 'The account number.';

COMMENT ON COLUMN treasury.fip_principal_outstanding_table2.account_desc IS 'The account name associated with the account number.';

COMMENT ON COLUMN treasury.fip_principal_outstanding_table2.inflation_comp_accrued IS 'The inflation compensation accured for the given account.';

COMMENT ON COLUMN treasury.fip_principal_outstanding_table2.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.fip_statement_of_account_table1 (
	record_date DATE,
	account_number_tas TEXT,
	account_name TEXT,
	date_range TEXT,
	line_item_nm TEXT,
	increase NUMERIC,
	decrease NUMERIC,
	src_line_nbr BIGINT
);

CREATE INDEX IF NOT EXISTS fip_statement_of_account_table1_record_date_idx ON treasury.fip_statement_of_account_table1 (record_date);

COMMENT ON TABLE treasury.fip_statement_of_account_table1 IS 'CARS Reporting. Each line item represents a single line item description''s amount for a specific account statement number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table1.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table1.account_number_tas IS 'The TAS account number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table1.account_name IS 'The account name associated with the TAS account number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table1.date_range IS 'The date range the statement of account report is representing.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table1.line_item_nm IS 'The line item name for a specific TAS account number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table1.increase IS 'The amount the line item increased.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table1.decrease IS 'The amount the line item decreased.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table1.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.fip_statement_of_account_table2 (
	record_date DATE,
	account_number_tas TEXT,
	account_name TEXT,
	date_range TEXT,
	sub_category TEXT,
	line_item_nm TEXT,
	beginning_balance NUMERIC,
	net_change NUMERIC,
	ending_balance NUMERIC,
	src_line_nbr BIGINT
);

CREATE INDEX IF NOT EXISTS fip_statement_of_account_table2_record_date_idx ON treasury.fip_statement_of_account_table2 (record_date);

COMMENT ON TABLE treasury.fip_statement_of_account_table2 IS 'Account Position Summary. Each line item represents a single line item description''s beginning balance, net change, and ending balance for a specific account statement number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table2.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table2.account_number_tas IS 'The TAS account number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table2.account_name IS 'The account name associated with the TAS account number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table2.date_range IS 'The date range the statement of account report is representing.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table2.sub_category IS 'The sub category for specific line items for a specific TAS account number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table2.line_item_nm IS 'The line item name for a specific TAS account number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table2.beginning_balance IS 'The beginning balance of a specific line item.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table2.net_change IS 'The net change for a specific line item.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table2.ending_balance IS 'The ending balance for a specific line item.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table2.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.fip_statement_of_account_table3 (
	record_date DATE,
	account_number_tas TEXT,
	account_name TEXT,
	date_range TEXT,
	trans_date DATE,
	memo_no TEXT,
	sub_category TEXT,
	principal_inflation_comp NUMERIC,
	unrealized_discount NUMERIC,
	premium_discount_recognized NUMERIC,
	interest_inflation_earnings NUMERIC,
	total_investments NUMERIC,
	total_redemptions NUMERIC,
	total_inflation_purchased_sold NUMERIC,
	src_line_nbr BIGINT
);

CREATE INDEX IF NOT EXISTS fip_statement_of_account_table3_record_date_idx ON treasury.fip_statement_of_account_table3 (record_date);

COMMENT ON TABLE treasury.fip_statement_of_account_table3 IS 'Transaction Detail. Each line item represents a the trans date, memo number and various amounts for a specific account statement number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.account_number_tas IS 'The TAS account number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.account_name IS 'The account name associated with the TAS account number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.date_range IS 'The date range the statement of account report is representing.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.trans_date IS 'The transaction date for a specific TAS account number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.memo_no IS 'The memo number for a specific TAS account number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.sub_category IS 'The sub category for specific line items for a specific TAS account number.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.principal_inflation_comp IS 'The inflation compensation amount for a specific sub category.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.unrealized_discount IS 'The unrealized discount amount for a specific sub category.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.premium_discount_recognized IS 'The premium discount recognized amount for a specific sub category.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.interest_inflation_earnings IS 'The interest inflation earnings amount for a specific sub category.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.total_investments IS 'The total Investments amount for a specific sub category.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.total_redemptions IS 'The total redemptions amount for a specific sub category.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.total_inflation_purchased_sold IS 'The total inflation purchased sold amount for a specific sub category.';

COMMENT ON COLUMN treasury.fip_statement_of_account_table3.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.frn_daily_indexes (
	record_date DATE,
	frn TEXT,
	cusip TEXT,
	original_dated_date DATE,
	original_issue_date DATE,
	maturity_date DATE,
	spread NUMERIC,
	start_of_accrual_period DATE,
	end_of_accrual_period DATE,
	daily_index NUMERIC,
	daily_int_accrual_rate NUMERIC,
	daily_accrued_int_per100 NUMERIC,
	accr_int_per100_pmt_period NUMERIC
);

COMMENT ON TABLE treasury.frn_daily_indexes IS 'FRN Daily Indexes. Each row represents the daily index applied to that CUSIP on the accrual period. Additional detail is provided for various dates, the spread and the associated daily indexes.';

COMMENT ON COLUMN treasury.frn_daily_indexes.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.frn_daily_indexes.frn IS 'The term of the floating rate notes. Value will be 2-Year.';

COMMENT ON COLUMN treasury.frn_daily_indexes.cusip IS 'A unique nine-character combination assigned to the security being announced/auctioned. They are provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association.';

COMMENT ON COLUMN treasury.frn_daily_indexes.original_dated_date IS 'The date that the original issue of the security being announced/auctioned began accruing interest.';

COMMENT ON COLUMN treasury.frn_daily_indexes.original_issue_date IS 'Date on which the security being announced/auctioned was issued for the first time.';

COMMENT ON COLUMN treasury.frn_daily_indexes.maturity_date IS 'Date which the face value, or inflation-adjusted principal of the security being announced/auctioned is paid to investor. Security also ceases to earn interest on this date.';

COMMENT ON COLUMN treasury.frn_daily_indexes.spread IS 'The fixed amount over the life of a floating rate note that is added to the index rate in order to determine the interest rate of the floating rate note. The spread will be determined in the auction of a new floating rate note and is expressed in tenths of a basis point (i.e., to three decimals). Additionally, the spread will be equal to the high discount margin at the time a new floating rate note is auctioned.';

COMMENT ON COLUMN treasury.frn_daily_indexes.start_of_accrual_period IS 'The start of the 2 day accrual period';

COMMENT ON COLUMN treasury.frn_daily_indexes.end_of_accrual_period IS 'The end of the 2 day accrual period';

COMMENT ON COLUMN treasury.frn_daily_indexes.daily_index IS 'This rate is tied to the highest accepted discount rate of the most recent 13-week Treasury bill. We auction the 13-week Treasury bill every week, so the index rate of an FRN is reset every week.';

COMMENT ON COLUMN treasury.frn_daily_indexes.daily_int_accrual_rate IS 'The interest applied to the FRN''s par value every day.';

COMMENT ON COLUMN treasury.frn_daily_indexes.daily_accrued_int_per100 IS 'The amount of accrued interest an investor pays per $100.';

COMMENT ON COLUMN treasury.frn_daily_indexes.accr_int_per100_pmt_period IS 'The accrued interest paid per $100 per payment period.';

CREATE TABLE IF NOT EXISTS treasury.frn_daily_indexes_v2 (
	record_date DATE,
	frn TEXT,
	cusip TEXT,
	original_dated_date DATE,
	original_issue_date DATE,
	maturity_date DATE,
	spread NUMERIC,
	start_of_accrual_period DATE,
	end_of_accrual_period DATE,
	daily_index NUMERIC,
	daily_int_accrual_rate NUMERIC,
	daily_accrued_int NUMERIC,
	int_pymt_period_accrued_int NUMERIC,
	accr_int_per_amt NUMERIC,
	xml_link TEXT
);

COMMENT ON TABLE treasury.frn_daily_indexes_v2 IS 'FRN Daily Indexes (Updated). Each row represents the daily index applied to that CUSIP on the accrual period. Additional detail is provided for various dates, the spread and the associated daily indexes.';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.frn IS 'The term of the floating rate notes. Value will be 2-Year.';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.cusip IS 'A unique nine-character combination assigned to the security being announced/auctioned. They are provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association.';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.original_dated_date IS 'The date that the original issue of the security being announced/auctioned began accruing interest.';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.original_issue_date IS 'Date on which the security being announced/auctioned was issued for the first time.';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.maturity_date IS 'Date which the face value, or inflation-adjusted principal of the security being announced/auctioned is paid to investor. Security also ceases to earn interest on this date.';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.spread IS 'Fixed amount over the life of a Floating Rate Note (FRN) that is added to the index rate in order to determine the interest rate of the security.';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.start_of_accrual_period IS 'Start of the Interest Accrual period.';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.end_of_accrual_period IS 'End of the Interest Accrual period.';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.daily_index IS 'Daily Index Rate for Floating Rate Notes (FRNs).';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.daily_int_accrual_rate IS 'Daily Interest Accrual percentage for Floating Rate Notes (FRNs).';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.daily_accrued_int IS 'Daily Accrued Interest amount for Floating Rate Notes (FRNs).';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.int_pymt_period_accrued_int IS 'Total Accrued Interest for payment period for Floating Rate Notes (FRNs).';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.accr_int_per_amt IS 'Amount that accrued interest is calculated per ($100 or $1000).';

COMMENT ON COLUMN treasury.frn_daily_indexes_v2.xml_link IS 'The file name used for a Floating Rate Notes (FRN) XML.';

CREATE TABLE IF NOT EXISTS treasury.gas_daily_activity_totals (
	record_date DATE,
	total_desc TEXT,
	daily_opening_balance_amt NUMERIC,
	daily_issued_amt NUMERIC,
	daily_redeemed_amt NUMERIC,
	mtd_opening_balance_amt NUMERIC,
	mtd_issued_amt NUMERIC,
	mtd_redeemed_amt NUMERIC,
	fytd_opening_balance_amt NUMERIC,
	fytd_issued_amt NUMERIC,
	fytd_redeemed_amt NUMERIC,
	daily_ending_balance_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.gas_daily_activity_totals IS 'Government Account Series Daily Activity Totals. Each row represents the daily, month-to-date, and fiscal-year-to-date daily opening balance, issued, and redeemed activity amounts categorized by the Held by the Public and Intragovernmental Holdings subtotals and Total Government Account Series.';

COMMENT ON COLUMN treasury.gas_daily_activity_totals.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.gas_daily_activity_totals.total_desc IS 'The total line item representing either the Held by the Public or Intragovernmental Holdings subtotals or the overall Government Account Series total.';

COMMENT ON COLUMN treasury.gas_daily_activity_totals.daily_opening_balance_amt IS 'The opening balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_daily_activity_totals.daily_issued_amt IS 'The issued amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_daily_activity_totals.daily_redeemed_amt IS 'The redeemed balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_daily_activity_totals.mtd_opening_balance_amt IS 'The month-to-date opening balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_daily_activity_totals.mtd_issued_amt IS 'The month-to-date issued amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_daily_activity_totals.mtd_redeemed_amt IS 'The month-to-date redeemed amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_daily_activity_totals.fytd_opening_balance_amt IS 'The fiscal-year-to-date opening balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_daily_activity_totals.fytd_issued_amt IS 'The fiscal-year-to-date issued amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_daily_activity_totals.fytd_redeemed_amt IS 'The fiscal-year-to-date redeemed amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_daily_activity_totals.daily_ending_balance_amt IS 'The closing balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_daily_activity_totals.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.gas_held_by_public_daily_activity (
	record_date DATE,
	account_desc TEXT,
	daily_opening_balance_amt NUMERIC,
	daily_issued_amt NUMERIC,
	daily_redeemed_amt NUMERIC,
	mtd_opening_balance_amt NUMERIC,
	mtd_issued_amt NUMERIC,
	mtd_redeemed_amt NUMERIC,
	fytd_opening_balance_amt NUMERIC,
	fytd_issued_amt NUMERIC,
	fytd_redeemed_amt NUMERIC,
	daily_ending_balance_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.gas_held_by_public_daily_activity IS 'Held by the Public Daily Activity. Each row represents the daily, month-to-date, and fiscal-year-to-date daily opening balance, issued, and redeemed activity amounts categorized by Held by the Public specific account descriptions.';

COMMENT ON COLUMN treasury.gas_held_by_public_daily_activity.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.gas_held_by_public_daily_activity.account_desc IS 'The specific federal government account that holds the GAS securities.';

COMMENT ON COLUMN treasury.gas_held_by_public_daily_activity.daily_opening_balance_amt IS 'The opening balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_held_by_public_daily_activity.daily_issued_amt IS 'The issued amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_held_by_public_daily_activity.daily_redeemed_amt IS 'The redeemed balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_held_by_public_daily_activity.mtd_opening_balance_amt IS 'The month-to-date opening balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_held_by_public_daily_activity.mtd_issued_amt IS 'The month-to-date issued amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_held_by_public_daily_activity.mtd_redeemed_amt IS 'The month-to-date redeemed amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_held_by_public_daily_activity.fytd_opening_balance_amt IS 'The fiscal-year-to-date opening balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_held_by_public_daily_activity.fytd_issued_amt IS 'The fiscal-year-to-date issued amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_held_by_public_daily_activity.fytd_redeemed_amt IS 'The fiscal-year-to-date redeemed amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_held_by_public_daily_activity.daily_ending_balance_amt IS 'The closing balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_held_by_public_daily_activity.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.gas_intragov_holdings_daily_activity (
	record_date DATE,
	account_desc TEXT,
	daily_opening_balance_amt NUMERIC,
	daily_issued_amt NUMERIC,
	daily_redeemed_amt NUMERIC,
	mtd_opening_balance_amt NUMERIC,
	mtd_issued_amt NUMERIC,
	mtd_redeemed_amt NUMERIC,
	fytd_opening_balance_amt NUMERIC,
	fytd_issued_amt NUMERIC,
	fytd_redeemed_amt NUMERIC,
	daily_ending_balance_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.gas_intragov_holdings_daily_activity IS 'Intragovernmental Holdings Daily Activity. Each row represents the daily, month-to-date, and fiscal-year-to-date daily opening balance, issued, and redeemed activity amounts categorized by Intragovernmental Holdings specific account descriptions.';

COMMENT ON COLUMN treasury.gas_intragov_holdings_daily_activity.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.gas_intragov_holdings_daily_activity.account_desc IS 'The specific federal government account that holds the GAS securities.';

COMMENT ON COLUMN treasury.gas_intragov_holdings_daily_activity.daily_opening_balance_amt IS 'The opening balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_intragov_holdings_daily_activity.daily_issued_amt IS 'The issued amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_intragov_holdings_daily_activity.daily_redeemed_amt IS 'The redeemed balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_intragov_holdings_daily_activity.mtd_opening_balance_amt IS 'The month-to-date opening balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_intragov_holdings_daily_activity.mtd_issued_amt IS 'The month-to-date issued amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_intragov_holdings_daily_activity.mtd_redeemed_amt IS 'The month-to-date redeemed amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_intragov_holdings_daily_activity.fytd_opening_balance_amt IS 'The fiscal-year-to-date opening balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_intragov_holdings_daily_activity.fytd_issued_amt IS 'The fiscal-year-to-date issued amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_intragov_holdings_daily_activity.fytd_redeemed_amt IS 'The fiscal-year-to-date redeemed amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_intragov_holdings_daily_activity.daily_ending_balance_amt IS 'The closing balance amount of Government Account Series for the indicated record date.';

COMMENT ON COLUMN treasury.gas_intragov_holdings_daily_activity.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.gift_contributions (
	record_date DATE,
	contribution_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.gift_contributions IS 'Gift Contributions to Reduce the Public Debt. Each row represents the total amount of gifts donated to the United States Government to reduce debt held by the public for a given period.';

COMMENT ON COLUMN treasury.gift_contributions.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.gift_contributions.contribution_amt IS 'The gift contribution is gifts donated to the United States Government to reduce debt held by the public.';

COMMENT ON COLUMN treasury.gift_contributions.src_line_nbr IS 'Indicates the row of the corresponding table where a data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.gold_reserve (
	record_date DATE,
	facility_desc TEXT,
	form_desc TEXT,
	location_desc TEXT,
	fine_troy_ounce_qty NUMERIC,
	book_value_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.gold_reserve IS 'U.S. Treasury-Owned Gold. Each row represents the amount in fine troy ounces of gold held, and the book value dollar amount at a U.S. Treasury-maintained location for a given period.';

COMMENT ON COLUMN treasury.gold_reserve.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.gold_reserve.facility_desc IS 'Type of facility housing gold reserve.';

COMMENT ON COLUMN treasury.gold_reserve.form_desc IS 'Form in which the gold reserve is held.';

COMMENT ON COLUMN treasury.gold_reserve.location_desc IS 'Location of the gold reserve.';

COMMENT ON COLUMN treasury.gold_reserve.fine_troy_ounce_qty IS 'Precious Metals measurement.';

COMMENT ON COLUMN treasury.gold_reserve.book_value_amt IS 'Value assigned to a Fine Troy Ounce by the U.S. Treasury.';

COMMENT ON COLUMN treasury.gold_reserve.src_line_nbr IS 'Indicates the row of the corresponding table where a data point can be found. This can assist in structuring the data in a similar format to the published report and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.harbor_maintenance_trust_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_mil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.harbor_maintenance_trust_fund_expected IS 'Harbor Maintenance Trust Fund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_expected.fiscal_year_expected_mil_amt IS 'Amount associated with Line Item Description Or Code. (in Millions)';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.harbor_maintenance_trust_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	line_item_desc TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.harbor_maintenance_trust_fund_results IS 'Harbor Maintenance Trust Fund Results of Operation. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_results.line_item_desc IS 'Description of operating, budget, or other line item.';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.harbor_maintenance_trust_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.hazardous_substance_superfund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_mil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.hazardous_substance_superfund_expected IS 'Hazardous Substance Superfund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_expected.fiscal_year_expected_mil_amt IS 'Amount associated with Line Item Description Or Code. (in Millions)';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.hazardous_substance_superfund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.hazardous_substance_superfund_results IS 'Hazardous Substance Superfund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.hazardous_substance_superfund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.highway_trust_fund (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_bil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.highway_trust_fund IS 'Highway Trust Fund. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.highway_trust_fund.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.highway_trust_fund.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.highway_trust_fund.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.highway_trust_fund.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.highway_trust_fund.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.highway_trust_fund.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.highway_trust_fund.fiscal_year_expected_bil_amt IS 'Amount associated with Line Item Description Or Code. (in Billions)';

COMMENT ON COLUMN treasury.highway_trust_fund.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.highway_trust_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	line_item_desc TEXT,
	fiscal_year_expected_bil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.highway_trust_fund_expected IS 'Highway Trust Fund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.highway_trust_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.highway_trust_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.highway_trust_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.highway_trust_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.highway_trust_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.highway_trust_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.highway_trust_fund_expected.line_item_desc IS 'Description of operating, budget, or other line item.';

COMMENT ON COLUMN treasury.highway_trust_fund_expected.fiscal_year_expected_bil_amt IS 'Amount associated with Line Item Description Or Code. (in Billions)';

COMMENT ON COLUMN treasury.highway_trust_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.highway_trust_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	line_item_desc TEXT,
	irc_section_cd TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.highway_trust_fund_results IS 'Highway Trust Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.highway_trust_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.highway_trust_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.highway_trust_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.highway_trust_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.highway_trust_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.highway_trust_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.highway_trust_fund_results.line_item_desc IS 'Description of operating, budget, or other line item.';

COMMENT ON COLUMN treasury.highway_trust_fund_results.irc_section_cd IS 'The Internal Revenue Code section associated with the line item.';

COMMENT ON COLUMN treasury.highway_trust_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.highway_trust_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.i_bonds_interest_rates (
	earning_period TEXT,
	earning_period_start DATE,
	earning_period_end DATE,
	issue_year_month TEXT,
	fixed_rate NUMERIC,
	semi_annual_inflation_rate NUMERIC,
	combined_rate NUMERIC
);

COMMENT ON TABLE treasury.i_bonds_interest_rates IS 'I Bonds Interest Rates Table. Each row represents the fixed rate, inflation rate, and resulting combined rate or each issue year and month for each earning period.';

COMMENT ON COLUMN treasury.i_bonds_interest_rates.earning_period IS 'The starting month of the six-month period when interest is earned. Values are reflective of either May or November of each year.';

COMMENT ON COLUMN treasury.i_bonds_interest_rates.earning_period_start IS 'The start date of the six-month period when interest is earned. Values are reflective of either the first day of May or November.';

COMMENT ON COLUMN treasury.i_bonds_interest_rates.earning_period_end IS 'The end date of the six-month period when interest is earned. Values are reflective of either the last day of April or October.';

COMMENT ON COLUMN treasury.i_bonds_interest_rates.issue_year_month IS 'The year and month in which the I bond was issued.';

COMMENT ON COLUMN treasury.i_bonds_interest_rates.fixed_rate IS 'The fixed rate is the rate of interest when the bond is purchased. The fixed rate is announced every May 1 and November 1. It applies to all bonds issued during the following 6 months and for the life of the bond. The fixed rate is an annual rate and never changes.';

COMMENT ON COLUMN treasury.i_bonds_interest_rates.semi_annual_inflation_rate IS 'The semi-annual inflation rate is based on changes in the non-seasonally adjusted Consumer Price Index for all Urban Consumers (CPI-U) for all items, including food and energy. It is set every May 1 and November 1.';

COMMENT ON COLUMN treasury.i_bonds_interest_rates.combined_rate IS 'The combined rate is calculated using the fixed rate and inflation rate. Also referred to as the composite rate or earnings rate. It changes every 6 months as the inflation rate changes. I bonds protect buyers from inflation because when inflation increases, the combined rate increases. Composite rate formula: Fixed rate + (2 x semiannual inflation rate) + (fixed rate x semiannual inflation rate)';

CREATE TABLE IF NOT EXISTS treasury.income_tax_refunds_issued (
	record_date DATE,
	tax_refund_type TEXT,
	tax_refund_type_desc TEXT,
	tax_refund_today_amt NUMERIC,
	tax_refund_mtd_amt NUMERIC,
	tax_refund_fytd_amt NUMERIC,
	table_nbr TEXT,
	table_nm TEXT,
	sub_table_name TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.income_tax_refunds_issued IS 'Income Tax Refunds Issued. Each row represents the amount of income tax refunds issued for record_date, month-to-date, and year-to-date.';

COMMENT ON COLUMN treasury.income_tax_refunds_issued.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.income_tax_refunds_issued.tax_refund_type IS 'Tier one of a two-tier hierarchy for categorizing federal tax refunds. Indicates whether the refunds were to individuals or businesses. IRS Refunds Individual represents the amount that the Internal Revenue Service will pay to a taxpayer based on an overpayment of estimated tax or employer withholding taxes during the year. IRS Tax Refunds Business represents refunds of taxes on corporation income and on unrelated business income from tax-exempt organizations. The Advanced Child Tax Credit allows eligible families to receive a portion of their Child Tax Credit in periodic payments before filing their tax return, providing earlier access to funds. An Economic Impact Payment (EIP) is a government-issued payment to eligible individuals, designed as an advance tax credit to provide financial relief during the COVID-19 pandemic.';

COMMENT ON COLUMN treasury.income_tax_refunds_issued.tax_refund_type_desc IS 'Tier two of a two-tier hierarchy for categorizing federal tax refunds. Indicates whether the refunds were transmitted by check or electronic funds transfer (EFT). Null values contained within this field are due to DTS structure changes which occurred in February 2023.';

COMMENT ON COLUMN treasury.income_tax_refunds_issued.tax_refund_today_amt IS 'The total value of federal tax refunds for the day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.income_tax_refunds_issued.tax_refund_mtd_amt IS 'The month to date value of federal tax refunds for the month. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.income_tax_refunds_issued.tax_refund_fytd_amt IS 'The fiscal year to date value of federal tax refunds for the fiscal year. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.income_tax_refunds_issued.table_nbr IS 'The corresponding table number in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.income_tax_refunds_issued.table_nm IS 'The name of the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.income_tax_refunds_issued.sub_table_name IS 'Additional detail about the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.income_tax_refunds_issued.src_line_nbr IS 'Indicates the row of the corresponding table on the Daily Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Daily Treasury Statement and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.inland_waterways_trust_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_mil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.inland_waterways_trust_fund_expected IS 'Inland Waterways Trust Fund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_expected.fiscal_year_expected_mil_amt IS 'Amount associated with Line Item Description Or Code. (in Millions)';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.inland_waterways_trust_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.inland_waterways_trust_fund_results IS 'Inland Waterways Trust Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.inland_waterways_trust_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.insurance_amounts (
	record_date DATE,
	stmt_fiscal_year SMALLINT,
	restmt_flag TEXT,
	account_desc TEXT,
	line_item_desc TEXT,
	social_security_tril_amt NUMERIC,
	medicare_hi_tril_amt NUMERIC,
	medicare_smi_tril_amt NUMERIC,
	other_tril_amt NUMERIC,
	total_tril_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.insurance_amounts IS 'Statements of Changes in Social Insurance Amounts. Each row represents the projection amount in trillions for Social Security, Medicare Part A, Medicare Part B, Other, and the total across all social insurance programs for the associated Line Item Description in a given fiscal year.';

COMMENT ON COLUMN treasury.insurance_amounts.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.insurance_amounts.stmt_fiscal_year IS 'The fiscal year of the Statement. The federal government fiscal year runs from October 1 to September 30. For restatements, the year will be the previous fiscal year compared to the record_fiscal_year.';

COMMENT ON COLUMN treasury.insurance_amounts.restmt_flag IS 'Either a Y denoting that the line item is a restatement or a N denoting that the line item is the original.';

COMMENT ON COLUMN treasury.insurance_amounts.account_desc IS 'Either a beginning or end of year open group measure or a reason for changes in that NPV measure. The open group includes all current and future participants in a program.';

COMMENT ON COLUMN treasury.insurance_amounts.line_item_desc IS 'Either a beginning or end of year open group measure or a detailed description of a reason for changes in the NPV measure.';

COMMENT ON COLUMN treasury.insurance_amounts.social_security_tril_amt IS 'Social Security amount for the line item.';

COMMENT ON COLUMN treasury.insurance_amounts.medicare_hi_tril_amt IS 'Medicare Hospital Insurance (Part A) amount for the line item.';

COMMENT ON COLUMN treasury.insurance_amounts.medicare_smi_tril_amt IS 'Medicare Supplementary Medical Inusrance (Parts B and D) amount for the line item.';

COMMENT ON COLUMN treasury.insurance_amounts.other_tril_amt IS 'Other social insurance programs amount for the line item.';

COMMENT ON COLUMN treasury.insurance_amounts.total_tril_amt IS 'Total amount across all social insurance programs for the line item.';

COMMENT ON COLUMN treasury.insurance_amounts.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.inter_agency_tax_transfers (
	record_date DATE,
	classification TEXT,
	today_amt NUMERIC,
	mtd_amt NUMERIC,
	fytd_amt NUMERIC,
	table_nbr TEXT,
	table_nm TEXT,
	sub_table_name TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.inter_agency_tax_transfers IS 'Inter-Agency Tax Transfers. Each row represents the amount of inter-agency tax transfers for record_date, month-to-date, and year-to-date.';

COMMENT ON COLUMN treasury.inter_agency_tax_transfers.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.inter_agency_tax_transfers.classification IS 'The classification of each inter-agency tax transfer for capturing transfers from various sources. Inter-agency Transfers are transfers between federal agencies that involves two or more different appropriations, funds, or receipt accounts. Corporation Income Taxes represent corporate income tax collected, as well as unrelated business income tax collected from tax-exempt organizations. Unrelated business income tax refers to an activity engaged in by a tax-exempt organization that is not related to the tax-exempt purpose of the organization (e.g., charitable, educational, etc.). Excise Taxes represent taxes that are paid when purchases are made on specific goods. Railroad Retirement Taxes represents taxes that are paid to fund railroad worker retirement benefits. Withheld Income and Employment Taxes represents Individual taxes that come in electronically through the Electronic Federal Tax Payment System (EFTPS).';

COMMENT ON COLUMN treasury.inter_agency_tax_transfers.today_amt IS 'The total value of inter-agency tax transfers for the day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.inter_agency_tax_transfers.mtd_amt IS 'The month to date value of inter-agency tax transfers for the month. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.inter_agency_tax_transfers.fytd_amt IS 'The fiscal year to date value of inter-agency tax transfers for the fiscal year. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.inter_agency_tax_transfers.table_nbr IS 'The corresponding table number in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.inter_agency_tax_transfers.table_nm IS 'The name of the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.inter_agency_tax_transfers.sub_table_name IS 'Additional detail about the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.inter_agency_tax_transfers.src_line_nbr IS 'Indicates the row of the corresponding table on the Daily Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Daily Treasury Statement and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.interest_cost_fund (
	record_date DATE,
	fund_id TEXT,
	fund_desc TEXT,
	cost_type_desc TEXT,
	net_premium_amt NUMERIC,
	net_discount_amt NUMERIC,
	accrued_int_amt NUMERIC,
	interest_paid_amt NUMERIC,
	inflation_comp_amt NUMERIC,
	month_total_amt NUMERIC,
	fytd_total_amt NUMERIC,
	src_line_nbr BIGINT
);

CREATE INDEX IF NOT EXISTS interest_cost_fund_record_date_idx ON treasury.interest_cost_fund (record_date);

COMMENT ON TABLE treasury.interest_cost_fund IS 'Federal Investments Program: Interest Cost by Fund. Premiums, discounts, accrued interest collected, interest payments, and inflation compensation for an account invested in Government Account Series (GAS) Securities.';

COMMENT ON COLUMN treasury.interest_cost_fund.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.interest_cost_fund.fund_id IS 'Treasury Account Symbol (TAS), representing individual appropriation, receipt, and other fund accounts for agencies and bureaus.';

COMMENT ON COLUMN treasury.interest_cost_fund.fund_desc IS 'Account Name';

COMMENT ON COLUMN treasury.interest_cost_fund.cost_type_desc IS 'The type of cost based accounting method used (cash or accrual basis).';

COMMENT ON COLUMN treasury.interest_cost_fund.net_premium_amt IS 'For cash basis accounts, the net premium amount represents the net of premiums paid and collected for an account. A positive value indicates that the value of premiums paid was greater than the value of premiums collected. For accrual basis accounts, the net premium amount represents the amount of premiums amortized. Investment accounts pay a premium on non-marketable securities when the purchase price exceeds $100 on the specific security being purchased.';

COMMENT ON COLUMN treasury.interest_cost_fund.net_discount_amt IS 'For cash basis accounts, the net discount amount represents the net of discounts deferred and collected for an account. A positive value indicates that the value of discounts deferred was greater than the value of discounts collected. For accrual basis accounts, the net premium amount represents the amount of discounts amortized. Investment accounts receive initial discount at time of purchase when the purchase price is below $100 for the specific security being purchased. The initial discount is reported when the non-marketable security matures.';

COMMENT ON COLUMN treasury.interest_cost_fund.accrued_int_amt IS 'The amount of interest accrued owed by Treasury to the investing agency as of the month-end date of the report.';

COMMENT ON COLUMN treasury.interest_cost_fund.interest_paid_amt IS 'The amount of interest paid by Treasury to investment accounts during the period reported.';

COMMENT ON COLUMN treasury.interest_cost_fund.inflation_comp_amt IS 'The amount of Inflation/deflation for investment accounts that had investments in Treasury Inflation Protection Securities (TIPS) during the period reported. Positive amounts reflect inflation and negative amounts reflect deflation.';

COMMENT ON COLUMN treasury.interest_cost_fund.month_total_amt IS 'Net change for the month in premiums, discounts, accrued interest collected, interest payments and inflation compensation for a given account.';

COMMENT ON COLUMN treasury.interest_cost_fund.fytd_total_amt IS 'Net changes for the fiscal year to date in premiums, discounts, accrued interest collected, interest payments and inflation compensation for a given account.';

COMMENT ON COLUMN treasury.interest_cost_fund.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.interest_expense (
	record_date DATE,
	expense_catg_desc TEXT,
	expense_group_desc TEXT,
	expense_type_desc TEXT,
	month_expense_amt NUMERIC,
	fytd_expense_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.interest_expense IS 'Interest Expense on the Public Debt Outstanding. Each row represents a security type''s amount of interest expense for a given period.';

COMMENT ON COLUMN treasury.interest_expense.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.interest_expense.expense_catg_desc IS 'Tier one of a three-tier hierarchy for categorizing interest expense. Indicates whether the interest expense was related to public debt or government account series debt.';

COMMENT ON COLUMN treasury.interest_expense.expense_group_desc IS 'Tier two of a three-tier hierarchy for categorizing interest expense.';

COMMENT ON COLUMN treasury.interest_expense.expense_type_desc IS 'Tier three of a three-tier hierarchy for categorizing interest expense.';

COMMENT ON COLUMN treasury.interest_expense.month_expense_amt IS 'Interest expense for the month.';

COMMENT ON COLUMN treasury.interest_expense.fytd_expense_amt IS 'The fiscal year to date interest expense for the fiscal year.';

COMMENT ON COLUMN treasury.interest_expense.src_line_nbr IS 'Indicates the row of the corresponding table where a data point can be found. This can assist in structuring the data in a similar format to the published report and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.interest_uninvested (
	record_date DATE,
	department_id TEXT,
	fund_id TEXT,
	interest_payable_amt NUMERIC,
	interest_expense_amt NUMERIC,
	agency_nm TEXT,
	tas_desc TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.interest_uninvested IS 'Federal Borrowings Program: Interest on Uninvested Funds. Treasury''s reported interest payable and interest expense corresponding with a specific borrowing account as of the end of the quarter.';

COMMENT ON COLUMN treasury.interest_uninvested.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.interest_uninvested.department_id IS 'The Department Identifier code associated with the borrowing account number.';

COMMENT ON COLUMN treasury.interest_uninvested.fund_id IS 'The General Ledger borrowing account number.';

COMMENT ON COLUMN treasury.interest_uninvested.interest_payable_amt IS 'The amount of interest owed by Treasury''s Credit Reform: Interest Paid on Uninvested Funds (020X1880) account to borrowing accounts that fall under the Federal Credit Reform Act of 1990, as amended (FCRA) as of the last calendar day of the most recent quarter. The amounts for the first three quarters of the Fiscal Year are estimated while the amounts for the fourth quarter are zero as all of the interest is collected by September 30 each fiscal year.';

COMMENT ON COLUMN treasury.interest_uninvested.interest_expense_amt IS 'The amount of Treasury''s Interest Expense for its Credit Reform: Interest Paid on Uninvested Funds (020X1880) account associated with borrowing accounts that fall under the Federal Credit Reform Act of 1990, as amended (FCRA) as of the last calendar day of the most recent quarter. The amounts for the first three quarters of the Fiscal Year are estimated while the amounts for the fourth quarter are actual as all of the interest is collected by September 30 each fiscal year.';

COMMENT ON COLUMN treasury.interest_uninvested.agency_nm IS 'Name of agency.';

COMMENT ON COLUMN treasury.interest_uninvested.tas_desc IS 'Treasury Account Symbol (TAS), representing individual appropriation, receipt, and other fund accounts for agencies and bureaus.';

COMMENT ON COLUMN treasury.interest_uninvested.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.jfics_congress_report (
	record_date DATE,
	judgment_type_cd TEXT,
	defendant_agency_nm TEXT,
	submitting_agency_nm TEXT,
	control_nbr TEXT,
	plaintiffs_counsel_nm TEXT,
	payment_id TEXT,
	payment_sent_dt DATE,
	confirmed_payment_amt NUMERIC,
	principal_amt NUMERIC,
	principal_citation_cd TEXT,
	principal_citation_desc TEXT,
	attorneys_fee_amt NUMERIC,
	attorneys_fee_citation_cd TEXT,
	attorneys_fee_citation_desc TEXT,
	cost_amt NUMERIC,
	cost_citation_cd TEXT,
	cost_citation_desc TEXT,
	interest_amt NUMERIC,
	interest_citation_cd TEXT,
	interest_citation_desc TEXT,
	src_line_nbr BIGINT
);

CREATE INDEX IF NOT EXISTS jfics_congress_report_record_date_idx ON treasury.jfics_congress_report (record_date);

COMMENT ON TABLE treasury.jfics_congress_report IS 'Judgment Fund: Annual Report to Congress. Each row represents a record of a payment made through the Judgment Fund.';

COMMENT ON COLUMN treasury.jfics_congress_report.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.jfics_congress_report.judgment_type_cd IS 'The type of claim which is either administrative or litigative. Administrative indicates a payment resulting from a claim that is filed and resolved at the agency level, before any lawsuit is filed, typically under the Federal Tort Claims Act. Litigative indicates a payment resulting from a claim that has entered formal litigation in court, typically paid pursuant to a court judgment, or a settlement approved during litigation.';

COMMENT ON COLUMN treasury.jfics_congress_report.defendant_agency_nm IS 'The agency against which the claim was filed.';

COMMENT ON COLUMN treasury.jfics_congress_report.submitting_agency_nm IS 'The agency submitting the claim.';

COMMENT ON COLUMN treasury.jfics_congress_report.control_nbr IS 'Internal tracking number assigned by the Bureau of the Fiscal Service (Fiscal Service).';

COMMENT ON COLUMN treasury.jfics_congress_report.plaintiffs_counsel_nm IS 'Legal representative for the plaintiff or claimant. This field is optional and is not always provided by the submitting agency in part because not every claimant has legal representation.';

COMMENT ON COLUMN treasury.jfics_congress_report.payment_id IS 'Payment identifier assigned by the Bureau of the Fiscal Service.';

COMMENT ON COLUMN treasury.jfics_congress_report.payment_sent_dt IS 'The date payment was issued by the Fiscal Service.';

COMMENT ON COLUMN treasury.jfics_congress_report.confirmed_payment_amt IS 'Total amount paid to the claimant. This will include some or all of the following components: principal, attorney fees, costs, and interest.';

COMMENT ON COLUMN treasury.jfics_congress_report.principal_amt IS 'Amount, if any, awarded except for costs, interest or attorney fees.';

COMMENT ON COLUMN treasury.jfics_congress_report.principal_citation_cd IS 'Legal statute under which the U.S. is liable, and amount is payable by the Judgment Fund.';

COMMENT ON COLUMN treasury.jfics_congress_report.principal_citation_desc IS 'Brief description of the legal statute resulting in payment of principal.';

COMMENT ON COLUMN treasury.jfics_congress_report.attorneys_fee_amt IS 'Amount, if any, specifically identified as attorney fees.';

COMMENT ON COLUMN treasury.jfics_congress_report.attorneys_fee_citation_cd IS 'Legal statute under which the U.S. is liable, and amount of attorney fees is payable by the Judgment Fund.';

COMMENT ON COLUMN treasury.jfics_congress_report.attorneys_fee_citation_desc IS 'Brief description of the legal statute resulting in payment of attorney fees.';

COMMENT ON COLUMN treasury.jfics_congress_report.cost_amt IS 'Amount, if any, awarded as costs.';

COMMENT ON COLUMN treasury.jfics_congress_report.cost_citation_cd IS 'Legal statute under which the U.S. is liable, and amount of costs is payable by the Judgment Fund (Typically 28 USC 1920).';

COMMENT ON COLUMN treasury.jfics_congress_report.cost_citation_desc IS 'Brief description of the legal statute resulting in payment of costs.';

COMMENT ON COLUMN treasury.jfics_congress_report.interest_amt IS 'Amount, if any, awarded as interest on principal.';

COMMENT ON COLUMN treasury.jfics_congress_report.interest_citation_cd IS 'Legal statute under which the U.S. is liable and amount of interest on the principal is payable by the Judgment Fund.';

COMMENT ON COLUMN treasury.jfics_congress_report.interest_citation_desc IS 'Brief description of the legal statute resulting in payment of interest.';

COMMENT ON COLUMN treasury.jfics_congress_report.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.leaking_storage_tank_trust_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_mil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.leaking_storage_tank_trust_fund_expected IS 'Leaking Underground Storage Tank Trust Fund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_expected.fiscal_year_expected_mil_amt IS 'Amount associated with Line Item Description Or Code. (in Millions)';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.leaking_storage_tank_trust_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.leaking_storage_tank_trust_fund_results IS 'Leaking Underground Storage Tank Trust Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.leaking_storage_tank_trust_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.long_term_projections (
	record_date DATE,
	account_desc TEXT,
	line_item_desc TEXT,
	current_year_proj_tril_amt NUMERIC,
	previous_year_proj_tril_amt NUMERIC,
	proj_tril_amt_change NUMERIC,
	current_year_percent_of_gdp NUMERIC,
	previous_year_percent_of_gdp NUMERIC,
	percent_of_gdp_change NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.long_term_projections IS 'Statements of Long-Term Fiscal Projections. Each row represents the present value of 75-year projection amounts in trillions for the current year and the previous year, projection amount change in trillions from the previous fiscal year, projections as a percent of GDP for both current and previous years, and change in the percent of GDP from the previous fiscal year for the associated Line Item Description in a given fiscal year.';

COMMENT ON COLUMN treasury.long_term_projections.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.long_term_projections.account_desc IS 'Either Receipts, Non-interest spending, Receipts less non-interest spending, or Fiscal gap. Receipts less non-interest spending is the total receipts minus the the total non-interest spending.';

COMMENT ON COLUMN treasury.long_term_projections.line_item_desc IS 'The major categories of the federal government''s receipts or non-interest spending.';

COMMENT ON COLUMN treasury.long_term_projections.current_year_proj_tril_amt IS 'The current year 75-year projection amount (in Trillions). The current year is equal to the fiscal year of the record date.';

COMMENT ON COLUMN treasury.long_term_projections.previous_year_proj_tril_amt IS 'The previous year 75-year projection amount (in Trillions). The previous year is equal to one year less than the fiscal year of the record date.';

COMMENT ON COLUMN treasury.long_term_projections.proj_tril_amt_change IS 'The current year 75-year projection amount less the previous year 75-year projection amount of the previous year (in Trillions).';

COMMENT ON COLUMN treasury.long_term_projections.current_year_percent_of_gdp IS 'Current year 75-year projection amount as a percentage of the 75-year present value of nominal GDP. Percent of GDP = Fiscal Year 75 year projection / GDP starting in Fiscal Year plus 1 year. The current year is equal to the fiscal year of the record date.';

COMMENT ON COLUMN treasury.long_term_projections.previous_year_percent_of_gdp IS 'Previous year 75-year projection amount as a percentage of the 75-year present value of nominal GDP. Percent of GDP = Fiscal Year 75 year projection / GDP starting in Fiscal Year plus 1 year. The previous year is equal to one year less than the fiscal year of the record date.';

COMMENT ON COLUMN treasury.long_term_projections.percent_of_gdp_change IS 'Current Year Percent of GDP less the Previous Year Percent of GDP.';

COMMENT ON COLUMN treasury.long_term_projections.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.monthly_treasury_disbursements (
	record_date DATE,
	agency_nm TEXT,
	bureau_nm TEXT,
	disbursement_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.monthly_treasury_disbursements IS 'Monthly Treasury Disbursements.';

COMMENT ON COLUMN treasury.monthly_treasury_disbursements.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.monthly_treasury_disbursements.agency_nm IS 'The name of the agency on behalf of which the Treaury disbursed payments.';

COMMENT ON COLUMN treasury.monthly_treasury_disbursements.bureau_nm IS 'The name of the bureau, within the agency, on behalf of which the Treaury disbursed payments. If no Bureau name is available, the Agency name has been used.';

COMMENT ON COLUMN treasury.monthly_treasury_disbursements.disbursement_amt IS 'The amount of the Treasury payment disbursed on behalf of the government agency and bureau listed. Each value represents the monthly amount for each recordd date.';

COMMENT ON COLUMN treasury.monthly_treasury_disbursements.src_line_nbr IS 'Indicates the row of the corresponding table where a data point can be found. This can assist in structuring the data in a similar format to the published report and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.mspd_table_1 (
	record_date DATE,
	security_type_desc TEXT,
	security_class_desc TEXT,
	debt_held_public_mil_amt NUMERIC,
	intragov_hold_mil_amt NUMERIC,
	total_mil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.mspd_table_1 IS 'Summary of Treasury Securities Outstanding. Each row represents the date, number, and amount of Treasury Securities broken down by security type and description.';

COMMENT ON COLUMN treasury.mspd_table_1.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mspd_table_1.security_type_desc IS 'Tier one of a two-tier hierarchy for categorizing Treasury securities. Indicates whether a security type is marketable or nonmarketable. Marketable securities can be traded on the secondary market and have ownership transferred from one person or entity to another. Non-marketable securities cannot be resold to other investors by the original holder.';

COMMENT ON COLUMN treasury.mspd_table_1.security_class_desc IS 'Tier two of a two-tier hierarchy for categorizing Treasury securities. Bills mature in one year or less and are sold at a discount from their face value, earning the holder interest when the security matures at its full face value. Notes mature in 1 to 10 years and pay interest every six months until they mature. Bonds mature in 20 to 30 years and pay interest every six months until they mature. Treasury Inflation-Protected Securities have a principal value that increases with inflation and decreases with deflation (as measured by the Consumer Price Index), while offering semiannual interest payments based on this adjusted principal. Floating Rate Notes are two year marketable securities which pay interest four times a year and has an interest rate that may change over time. Federal Financing Bank is a government corporation and instrumentality of the United States, established in 1973 under the supervision of the Treasury with the primary mission to centralize and reduce the borrowing costs of federal and federally-assisted agencies, ensuring that government debt does not disrupt private financial markets. Domestic Series are specialized certificates of indebtedness that the Treasury issues to specific domestic or international entities and cannot be traded or sold on the secondary market. State and Local Government Series are special purpose securities that Treasury issues to state and local governments to assist with compliance of federal tax laws and IRS regulations governing the investment of cash proceeds generated from a tax-exempt bond issuance. United States Savings Securities are issued directly to buyers (rather than auctioned) and are not traded in secondary markets. Government Account Series are non-marketable, non-transferable Treasury securities issued directly to federal government trust funds and agencies. Other Debt is classified as Subject to the Statutory Debt Limit or Not Subject to the Statutory Debt Limit. Some of the debt classified as subject to the Statutory Debt Limit include Mortgage Guaranty Insurance Company Tax and Loss Bonds, United States Saving Stamps, Armed Forces Leave Bonds, and other securities. Some of the Debt classified as Not Subject to the Statutory Debt Limit include United States Notes, National and Federal Reserve Bank Notes assumed by the United States on Deposit of lawful money for their retirement, Silver Certificates (Act of June 24 1967), and other securities.';

COMMENT ON COLUMN treasury.mspd_table_1.debt_held_public_mil_amt IS 'All federal debt held by individuals, corporations, state or local governments, Federal Reserve Banks, foreign governments, and other entities outside the United States Government less Federal Financing Bank securities. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.mspd_table_1.intragov_hold_mil_amt IS 'Government Account Series securities held by Government trust funds, revolving funds, and special funds; and Federal Financing Bank securities. A small amount of marketable securities are held by government accounts. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.mspd_table_1.total_mil_amt IS 'Total of Intragovernmental Holdings and Debt Held by the Public. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.mspd_table_1.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Statement of the Public Debt where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Statement of the Public Debt and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.mspd_table_2 (
	record_date DATE,
	debt_limit_desc TEXT,
	debt_limit_class1_desc TEXT,
	debt_limit_class2_desc TEXT,
	debt_held_public_mil_amt NUMERIC,
	intragov_hold_mil_amt NUMERIC,
	total_mil_amt NUMERIC,
	src_line_nbr BIGINT,
	marks TEXT
);

COMMENT ON TABLE treasury.mspd_table_2 IS 'Statutory Debt Limit. Each row represents debt that is subject to limit broken down by intragovernmental holdings, debt held by the public, and total debt as well as by classification and description.';

COMMENT ON COLUMN treasury.mspd_table_2.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mspd_table_2.debt_limit_desc IS 'Indicates whether or not the federal debt is subject to the limit.';

COMMENT ON COLUMN treasury.mspd_table_2.debt_limit_class1_desc IS 'Tier one of a two-tier hierarchy for categorizing federal debt subject to the limit. Total Public Debt Outstanding is the sum of marketable and nonmarketable securities and broken out into Debt Held by the Public, Intragovernmental Holding and the Totals. Less Debt Not Subject to Limit subtracts Other Debt from Toal Public Debt Outstanding, Unamortized Discount from Total Public Debt Outstanding, and Federal Financing Bank from Total Public Debt Outstanding. Plus Other Debt Subject to Limit adds Guaranteed Debt of Government Agencies to Public Debt Outstanding. Total Public Debt Subject to Limit is Total of Public Debt Outstanding subtracting Other Debt, Unamortized Discount and Federal Financing Bank then adding Guaranteed Debt of Government Agencies. Statutory Debt Limit is the legal maximum on the total amount of national debt the U.S. government is allowed to incur and often referred to as the debt ceiling. Balance of Staturtory Debt Limit refers to the remaining borrowing capacity derived by subtracting the Total Public Debt Subject to Limit from the Statutory Debt Limit.';

COMMENT ON COLUMN treasury.mspd_table_2.debt_limit_class2_desc IS 'Tier two of a two-tier hierarchy for categorizing federal debt subject to the limit. Other Debt includes a few distinct, legacy, or specialized forms of federal obligations and primarily includes matured, old debt issued before 1917 and old, retired currency and legacy circulating debt that Treasury is still resposible for redeeming. Unamortized Debt is the difference between the face value (par value) of discount-based securities and the actual lower price at which they were originally sold or auctioned. Federal Financing Bank represents securities issued by the Bank to federal government trust funds and agencies, primarily the Civil Service Retirement and Disability Fund (CSRDF). Guranteed Debt of Government Agencies are securities issued by specific federal entities where the principal and interest are explicitly backed by the U.S. government.';

COMMENT ON COLUMN treasury.mspd_table_2.debt_held_public_mil_amt IS 'All federal debt held by individuals, corporations, state or local governments, Federal Reserve Banks, foreign governments, and other entities outside the United States Government less Federal Financing Bank securities. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_2.intragov_hold_mil_amt IS 'Government Account Series securities held by Government trust funds, revolving funds, and special funds; and Federal Financing Bank securities. A small amount of marketable securities are held by government accounts. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_2.total_mil_amt IS 'Total of Intragovernmental Holdings and Debt Held by the Public. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_2.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Statement of the Public Debt where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Statement of the Public Debt and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mspd_table_2.marks IS 'Amounts printed as an asterisk instead of a number, by column. The Treasury uses it for an amount below $500 thousand; the amount itself is empty here.';

CREATE TABLE IF NOT EXISTS treasury.mspd_table_3 (
	record_date DATE,
	security_type_desc TEXT,
	series_cd TEXT,
	security_class1_desc TEXT,
	security_class2_desc TEXT,
	security_class3_desc TEXT,
	interest_rate_pct NUMERIC,
	yield_pct NUMERIC,
	issue_date DATE,
	maturity_date DATE,
	interest_pay_date_1 TEXT,
	interest_pay_date_2 TEXT,
	interest_pay_date_3 TEXT,
	interest_pay_date_4 TEXT,
	issued_amt NUMERIC,
	inflation_adj_amt NUMERIC,
	redeemed_amt NUMERIC,
	outstanding_amt NUMERIC,
	prior_month_outstanding_amt NUMERIC,
	current_month_issued_amt NUMERIC,
	current_month_redeemed_amt NUMERIC,
	current_month_outstanding_amt NUMERIC,
	src_line_nbr BIGINT,
	marks TEXT
);

CREATE INDEX IF NOT EXISTS mspd_table_3_record_date_idx ON treasury.mspd_table_3 (record_date);

COMMENT ON TABLE treasury.mspd_table_3 IS 'Detail of Treasury Securities Outstanding. Each row represents the monthly activity and value of securities outstanding by type of security.';

COMMENT ON COLUMN treasury.mspd_table_3.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mspd_table_3.security_type_desc IS 'Indicates whether a security type is marketable or nonmarketable. Marketable securities can be traded on the secondary market and have ownership transferred from one person or entity to another. Non-marketable securities cannot be resold to other investors by the original holder.';

COMMENT ON COLUMN treasury.mspd_table_3.series_cd IS 'The series code, associated with a marketable security, is a letter that acts as an internal tracking mechanism used by the U.S. Treasury for its coupon-bearing notes. The Treasury cycles through the alphabet to differentiate between successive offerings of securities that feature identical maturities. Series code is only available for data before 2014.';

COMMENT ON COLUMN treasury.mspd_table_3.security_class1_desc IS 'Tier one of a three-tier hierarchy for categorizing securities. Bills Maturity Value is the par amount that is paid when the term ends. Bills mature in one year or less and are sold at a discount from their face value, earning the holder interest when the security matures at its full face value. Notes mature in 1 to 10 years and pay interest every six months until they mature. Bonds mature in 20 to 30 years and pay interest every six months until they mature. Treasury Inflation-Protected Securities have a principal value that increases with inflation and decreases with deflation (as measured by the Consumer Price Index), while offering semiannual interest payments based on this adjusted principal. Floating Rate Notes are two year marketable securities which pay interest four times a year and has an interest rate that may change over time. Federal Financing Bank is a government corporation and instrumentality of the United States, established in 1973 under the supervision of the Treasury with the primary mission to centralize and reduce the borrowing costs of federal and federally-assisted agencies, ensuring that government debt does not disrupt private financial markets. Domestic Series are specialized certificates of indebtedness that the Treasury issues to specific domestic or international entities and cannot be traded or sold on the secondary market. State and Local Government Series are special purpose securities that Treasury issues to state and local governments to assist with compliance of federal tax laws and IRS regulations governing the investment of cash proceeds generated from a tax-exempt bond issuance. United States Savings Securities are issued directly to buyers (rather than auctioned) and are not traded in secondary markets. Government Account Series are non-marketable, non-transferable Treasury securities issued directly to federal government trust funds and agencies. Other Debt is classified as Subject to the Statutory Debt Limit or Not Subject to the Statutory Debt Limit. Some of the debt classified as subject to the Statutory Debt Limit include Mortgage Guaranty Insurance Company Tax and Loss Bonds, United States Saving Stamps, Armed Forces Leave Bonds, and other securities. Some of the Debt classified as Not Subject to the Statutory Debt Limit include United States Notes, National and Federal Reserve Bank Notes assumed by the United States on Deposit of lawful money for their retirement, Silver Certificates (Act of June 24 1967), and other securities. Total Public Debt Outstanding is federal debt held by individuals, corporations, state or local governments, the Federal Reserve Banks, and foreign entities outside of the U.S. government.';

COMMENT ON COLUMN treasury.mspd_table_3.security_class2_desc IS 'Tier two of a three-tier hierarchy for categorizing securities. This field includes CUSIP values which are a unique nine-character combination assigned to the security (bills, notes, bonds, TIPS, FRN). They are provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association. For more details regarding the specific values within this field please see the security_class2_desc field descriptions within the Detail of Marketable Treasury Securities Outstanding & Detail of Non-Marketable Treasury Securities Outstanding.';

COMMENT ON COLUMN treasury.mspd_table_3.security_class3_desc IS 'Tier three of a three-tier hierarchy for categorizing securities. Series EE are non-marketable, interest-bearing U.S. government savings bond, which are guaranteed to at least double in value over the typical 20-year initial term. Series HH are 20-year, non-marketable savings bond issued by the U.S. government that paid semi-annual interest based on a coupon rate. Series I are non-marketable securities issued by the U.S. government that earn a combination of a fixed interest rate and a variable inflation rate. Government Account Series - Intragovernmental Holdings represents non-marketable, non-transferable Treasury securities issued directly to federal government trust funds, revolving funds and special funds. For further information on Government Account Series classification descriptions please visit the Federal Account Symbols and Titles (The FAST Book) linked in the Notes and Known Limitations. United States Notes are legacy, retired, and non-interest-bearing paper currency that the U.S. government assumed legal responsibility to retire. National and Federal Reserve Bank Notes assumed by the United States on deposit of lawful money for their retirement represents legacy, out-of-circulation paper currency that was officially retired by Congress and for which the U.S. Treasury assumed the liability. National Bank Notes- banknotes issued by national banks chartered by the U.S. government under the National Banking Acts between 1863 and 1935. Federal Reserve Bank Notes- currency issued primarily in 1920''s and 1930''s by individual Federal Reserve Banks. Silver Certificates (Act of June 24, 1967) are outstanding, legacy paper currency that was originally issued by the U.S. Treasury and backed by physical silver reserves. Other (Not Subject to the Statutory Debt Limit) represents specific federal obligations that are officially exempted by law from the federal debt ceiling. Other (Total Subject to the Statutory Debt Limit) represents miscellaneous, non-marketable Treasury securities that are primarily specialized federal debt instruments, such as Government Account Series (GAS) securities (which are invested internally by trust funds), State and Local Government Series (SLGS), and various depositary bonds. Mortgage Guaranty Insurance Company Tax and Loss Bonds are non-interest bearing, nonmarketable U.S. Treasury securities issued under specific federal regulations to allow eligible insurance companies to defer tax liabilities. Total Subject to the Statutory Debt Limit is calculated by taking the Total Public Debt Outstanding and subtracting a few specific exempt categories.';

COMMENT ON COLUMN treasury.mspd_table_3.interest_rate_pct IS 'The annual percentage rate of interest paid on the par amount (or the inflation-adjusted principal) of a specific issue of notes and bonds.';

COMMENT ON COLUMN treasury.mspd_table_3.yield_pct IS 'For this dataset we are referring to the yield at auction. Yield means the annualized rate of return to maturity on a fixed principal security. Yield is expressed as a percentage. For an inflation-protected security, yield means the real yield. Yield is also referred to as yield to maturity.';

COMMENT ON COLUMN treasury.mspd_table_3.issue_date IS 'The date on which a security is transferred between two parties.';

COMMENT ON COLUMN treasury.mspd_table_3.maturity_date IS 'The date on which the principal of a security becomes due, and the security stops earning interest.';

COMMENT ON COLUMN treasury.mspd_table_3.interest_pay_date_1 IS 'The date on which Treasury pays out the interest earned on a security.';

COMMENT ON COLUMN treasury.mspd_table_3.interest_pay_date_2 IS 'The date on which Treasury pays out the interest earned on a security.';

COMMENT ON COLUMN treasury.mspd_table_3.interest_pay_date_3 IS 'The date on which Treasury pays out the interest earned on a security.';

COMMENT ON COLUMN treasury.mspd_table_3.interest_pay_date_4 IS 'The date on which Treasury pays out the interest earned on a security.';

COMMENT ON COLUMN treasury.mspd_table_3.issued_amt IS 'The principal amount of a security at issue date. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3.inflation_adj_amt IS 'Securities issued by Treasury where Treasury adjusts the par value of the security using the index ratio to reflect inflation compensation on a daily basis. Treasury issues these securities at a discount or premium, and they carry a stated rate of interest, payable semiannually. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3.redeemed_amt IS 'The payment of principal and any interest at maturity or pursuant to a call for redemption under the terms of the security. Or at the option of the owner, prior to maturity. This is also referred to as redemption. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3.outstanding_amt IS 'Amount outstanding represents the total par (principal amount) of marketable securities outstanding. The marketable securities include the discount and premium for treasury bills, notes, bonds, FRNs, and TIPS, all of which can be bought and sold in the secondary market at prevailing market prices. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3.prior_month_outstanding_amt IS 'Represents the total par (principal amount) of non-marketable securities outstanding at the end of the prior month. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3.current_month_issued_amt IS 'Represents the total par (principal amount) of non-marketable securities issued in the current month. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3.current_month_redeemed_amt IS 'Represents the total par (principal amount) of non-marketable securities redeemed in the current month. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3.current_month_outstanding_amt IS 'Represents the total par (principal amount) of non-marketable securities outstanding at the end of the current month. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Statement of the Public Debt where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Statement of the Public Debt and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mspd_table_3.marks IS 'Amounts printed as an asterisk instead of a number, by column. The Treasury uses it for an amount below $500 thousand; the amount itself is empty here.';

CREATE TABLE IF NOT EXISTS treasury.mspd_table_3_market (
	record_date DATE,
	security_type_desc TEXT,
	security_class1_desc TEXT,
	security_class2_desc TEXT,
	series_cd TEXT,
	interest_rate_pct NUMERIC,
	yield_pct NUMERIC,
	issue_date DATE,
	maturity_date DATE,
	interest_pay_date_1 TEXT,
	interest_pay_date_2 TEXT,
	interest_pay_date_3 TEXT,
	interest_pay_date_4 TEXT,
	issued_amt NUMERIC,
	inflation_adj_amt NUMERIC,
	redeemed_amt NUMERIC,
	outstanding_amt NUMERIC,
	src_line_nbr BIGINT,
	marks TEXT
);

CREATE INDEX IF NOT EXISTS mspd_table_3_market_record_date_idx ON treasury.mspd_table_3_market (record_date);

COMMENT ON TABLE treasury.mspd_table_3_market IS 'Detail of Marketable Treasury Securities Outstanding. Each row represents the monthly activity and value of securities outstanding by type of marketable security.';

COMMENT ON COLUMN treasury.mspd_table_3_market.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mspd_table_3_market.security_type_desc IS 'Indicates whether a security type is marketable or nonmarketable. Marketable securities can be traded on the secondary market and have ownership transferred from one person or entity to another. Non-marketable securities cannot be resold to other investors by the original holder.';

COMMENT ON COLUMN treasury.mspd_table_3_market.security_class1_desc IS 'Tier one of a three-tier hierarchy for categorizing securities. Marketable Treasury Bills, Notes, Bonds, and TIPS securities where ownership can be transferred from one person or entity to another. They can also be traded on the secondary market. Bills Maturity Value is the par amount that is paid when the term ends. Bills mature in one year or less and are sold at a discount from their face value, earning the holder interest when the security matures at its full face value. Notes mature in 1 to 10 years and pay interest every six months until they mature. Bonds mature in 20 to 30 years and pay interest every six months until they mature. Treasury Inflation-Protected Securities have a principal value that increases with inflation and decreases with deflation (as measured by the Consumer Price Index), while offering semiannual interest payments based on this adjusted principal. Floating Rate Notes are two year marketable securities which pay interest four times a year and has an interest rate that may change over time. Federal Financing Bank is a government corporation and instrumentality of the United States, established in 1973 under the supervision of the Treasury with the primary mission to centralize and reduce the borrowing costs of federal and federally-assisted agencies, ensuring that government debt does not disrupt private financial markets. Domestic Series are specialized certificates of indebtedness that the Treasury issues to specific domestic or international entities and cannot be traded or sold on the secondary market. State and Local Government Series are special purpose securities that Treasury issues to state and local governments to assist with compliance of federal tax laws and IRS regulations governing the investment of cash proceeds generated from a tax-exempt bond issuance. United States Savings Securities are issued directly to buyers (rather than auctioned) and are not traded in secondary markets. Government Account Series are non-marketable, non-transferable Treasury securities issued directly to federal government trust funds and agencies. Other Debt is classified as Subject to the Statutory Debt Limit or Not Subject to the Statutory Debt Limit. Some of the debt classified as subject to the Statutory Debt Limit include Mortgage Guaranty Insurance Company Tax and Loss Bonds, United States Saving Stamps, Armed Forces Leave Bonds, and other securities. Some of the Debt classified as Not Subject to the Statutory Debt Limit include United States Notes, National and Federal Reserve Bank Notes assumed by the United States on Deposit of lawful money for their retirement, Silver Certificates (Act of June 24 1967), and other securities. Total Public Debt Outstanding is federal debt held by individuals, corporations, state or local governments, the Federal Reserve Banks, and foreign entities outside of the U.S. government.';

COMMENT ON COLUMN treasury.mspd_table_3_market.security_class2_desc IS 'Tier two of a two-tier hierarchy for categorizing securities. This field includes CUSIP values which are a unique nine-character combination assigned to the security (bills, notes, bonds, TIPS, FRN). They are provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association. Total Unmatured Treasury Bills represents all short-term, zero-coupon U.S. government debt obligations that have not yet reached their maturity date. Total Matured Treasury Bills represents all short-term, zero-coupon U.S. government debt obligations that have reached their maturity date and have not been redeemed. Total Unmatured Treasury Notes represents securities with a fixed interest rate and maturities from two to 10 years that have not yet reached their maturity date. Total Matured Treasury Notes represents securities with a fixed interest rate and maturities from two to 10 years that have reached their maturity date and have not been redeemed. Total Unmatured Treasury Bonds represents long-term marketable U.S. government debt securities that have not yet reached their maturity date and includes fixed-rate 20-year and 30-year Treasury bonds, as well as zero-coupon STRIPS created from those bonds. Total Matured Treasury Bonds represents long-term marketable U.S. government outstanding and unredeemed securities that have reached their final maturity date and have officially stopped earning interest, but have not yet been cashed in or claimed by their owners.';

COMMENT ON COLUMN treasury.mspd_table_3_market.series_cd IS 'The series code, associated with a marketable security, is a letter that acts as an internal tracking mechanism used by the U.S. Treasury for its coupon-bearing notes. The Treasury cycles through the alphabet to differentiate between successive offerings of securities that feature identical maturities. Series code is only available for data before 2014.';

COMMENT ON COLUMN treasury.mspd_table_3_market.interest_rate_pct IS 'The annual percentage rate of interest paid on the par amount (or the inflation-adjusted principal) of a specific issue of notes and bonds.';

COMMENT ON COLUMN treasury.mspd_table_3_market.yield_pct IS 'For this dataset we are referring to the yield at auction. Yield means the annualized rate of return to maturity on a fixed principal security. Yield is expressed as a percentage. For an inflation-protected security, yield means the real yield. Yield is also referred to as yield to maturity.';

COMMENT ON COLUMN treasury.mspd_table_3_market.issue_date IS 'The date on which a security is transferred between two parties.';

COMMENT ON COLUMN treasury.mspd_table_3_market.maturity_date IS 'The date on which the principal of a security becomes due, and the security stops earning interest.';

COMMENT ON COLUMN treasury.mspd_table_3_market.interest_pay_date_1 IS 'A date on which Treasury pays out the interest earned on a security. Treasury securities pay interest on an annual, bi-annual, or quarterly basis.';

COMMENT ON COLUMN treasury.mspd_table_3_market.interest_pay_date_2 IS 'A date on which Treasury pays out the interest earned on a security. Treasury securities pay interest on an annual, bi-annual, or quarterly basis.';

COMMENT ON COLUMN treasury.mspd_table_3_market.interest_pay_date_3 IS 'A date on which Treasury pays out the interest earned on a security. Treasury securities pay interest on an annual, bi-annual, or quarterly basis.';

COMMENT ON COLUMN treasury.mspd_table_3_market.interest_pay_date_4 IS 'A date on which Treasury pays out the interest earned on a security. Treasury securities pay interest on an annual, bi-annual, or quarterly basis.';

COMMENT ON COLUMN treasury.mspd_table_3_market.issued_amt IS 'The principal amount of a security at issue date. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3_market.inflation_adj_amt IS 'Securities issued by Treasury where Treasury adjusts the par value of the security using the index ratio to reflect inflation compensation on a daily basis. Treasury issues these securities at a discount or premium, and they carry a stated rate of interest, payable semiannually. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3_market.redeemed_amt IS 'The payment of principal and any interest at maturity or pursuant to a call for redemption under the terms of the security, or at the option of the owner, prior to maturity. This is also referred to as a redemption. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3_market.outstanding_amt IS 'Amount outstanding represents the total par (principal amount) of marketable securities outstanding. The marketable securities include the discount and premium for treasury bills, notes, bonds, FRNs, and TIPS, all of which can be bought and sold in the secondary market at prevailing market prices. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3_market.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

COMMENT ON COLUMN treasury.mspd_table_3_market.marks IS 'Amounts printed as an asterisk instead of a number, by column. The Treasury uses it for an amount below $500 thousand; the amount itself is empty here.';

CREATE TABLE IF NOT EXISTS treasury.mspd_table_3_nonmarket (
	record_date DATE,
	security_type_desc TEXT,
	security_class1_desc TEXT,
	security_class2_desc TEXT,
	security_class3_desc TEXT,
	prior_month_outstanding_amt NUMERIC,
	current_month_issued_amt NUMERIC,
	current_month_redeemed_amt NUMERIC,
	current_month_outstanding_amt NUMERIC,
	maturity_date DATE,
	src_line_nbr BIGINT,
	marks TEXT
);

CREATE INDEX IF NOT EXISTS mspd_table_3_nonmarket_record_date_idx ON treasury.mspd_table_3_nonmarket (record_date);

COMMENT ON TABLE treasury.mspd_table_3_nonmarket IS 'Detail of Non-Marketable Treasury Securities Outstanding. Each row represents the monthly activity and value of securities outstanding by type of non-marketable security.';

COMMENT ON COLUMN treasury.mspd_table_3_nonmarket.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mspd_table_3_nonmarket.security_type_desc IS 'Indicates whether a security type is marketable or nonmarketable. Marketable securities can be traded on the secondary market and have ownership transferred from one person or entity to another. Non-marketable securities cannot be resold to other investors by the original holder.';

COMMENT ON COLUMN treasury.mspd_table_3_nonmarket.security_class1_desc IS 'Tier one of a three-tier hierarchy for categorizing securities. Non-marketable Treasury Bills, Notes, Bonds, and TIPS securities where ownership cannot be transferred from one person or entity to another. Bills Maturity Value is the par amount that is paid when the term ends. Bills mature in one year or less and are sold at a discount from their face value, earning the holder interest when the security matures at its full face value. Notes mature in 1 to 10 years and pay interest every six months until they mature. Bonds mature in 20 to 30 years and pay interest every six months until they mature. Treasury Inflation-Protected Securities have a principal value that increases with inflation and decreases with deflation (as measured by the Consumer Price Index), while offering semiannual interest payments based on this adjusted principal. Floating Rate Notes are two year marketable securities which pay interest four times a year and has an interest rate that may change over time. Federal Financing Bank is a government corporation and instrumentality of the United States, established in 1973 under the supervision of the Treasury with the primary mission to centralize and reduce the borrowing costs of federal and federally-assisted agencies, ensuring that government debt does not disrupt private financial markets. Domestic Series are specialized certificates of indebtedness that the Treasury issues to specific domestic or international entities and cannot be traded or sold on the secondary market. State and Local Government Series are special purpose securities that Treasury issues to state and local governments to assist with compliance of federal tax laws and IRS regulations governing the investment of cash proceeds generated from a tax-exempt bond issuance. United States Savings Securities are issued directly to buyers (rather than auctioned) and are not traded in secondary markets. Government Account Series are non-marketable, non-transferable Treasury securities issued directly to federal government trust funds and agencies. Other Debt is classified as Subject to the Statutory Debt Limit or Not Subject to the Statutory Debt Limit. Some of the debt classified as subject to the Statutory Debt Limit include Mortgage Guaranty Insurance Company Tax and Loss Bonds, United States Saving Stamps, Armed Forces Leave Bonds, and other securities. Some of the Debt classified as Not Subject to the Statutory Debt Limit include United States Notes, National and Federal Reserve Bank Notes assumed by the United States on Deposit of lawful money for their retirement, Silver Certificates (Act of June 24 1967), and other securities. Total Public Debt Outstanding is federal debt held by individuals, corporations, state or local governments, the Federal Reserve Banks, and foreign entities outside of the U.S. government.';

COMMENT ON COLUMN treasury.mspd_table_3_nonmarket.security_class2_desc IS 'Tier two of a three-tier hierarchy for categorizing securities. SPV Demand functions as a specialized demand deposit certificate of indebtedness to manage specific emergency credit and liquidity programs, such as those initiated during economic crises. Zero-coupon Treasury Bond represents the principal STRIPS that are held by institutional investors which are part of the Resolution Funding Corportation. Treasury Time Deposit - Certificates of Indebtedness (Various rates) is a certificate of indebtedness with a short-term fixed income security. Within the SLGS program, these are issued as either Time Deposit securities (which mature in 15 days to 1 year) or as special 90-day certificates issued during federal debt limit impasses. Treasury Time Deposit - Notes (Various rates) are non-marketable U.S. government securities sold exclusively by subscription to issuers of tax-advantaged bonds (such as cities, counties, and state authorities). Treasury Time Deposit - Bonds (Various rates) are non-marketable securities that are exclusively available to state and local governments and other issuers of tax-exempt municipal bonds. The Treasury created this specific bond program in 1972 to help local government entities invest their bond proceeds while strictly complying with IRS arbitrage and yield-restriction regulations. Treasury Demand Deposit are special, non-marketable Treasury securities sold directly to state and local governments to help them comply with federal tax laws regarding tax-exempt bond proceeds. United States Savings Bonds is a low-risk, interest-bearing security issued by the U.S. Department of the Treasury to individual investors. United States Individual Retirement Bonds are historical, non-marketable retirement savings securities and remain in the MSPD because a small amount of legacy bonds have not yet been redeemed by their owners. United States Retirement Plan Bonds are Non-marketable, special-issue Treasury securities issued directly to government agency trust funds—most notably the Civil Service Retirement and Disability Fund. United States Savings Stamps are issued by the U.S. Treasury Department and distributed through the U.S. Post Office beginning in World War I and ending in 1970. They allowed citizens to save small amounts of money (ranging from 10 cents to $5) toward purchasing government war bonds. Held By the Public (Government Account Series) are primarily non-marketable, special-issue Treasury securities issued directly to a specific class of non-federal entities, such as state and local governments. Intragovernmental Holdings (Government Account Series) represents federal trust funds, revolving funds, and special funds that have legislative authority to invest temporary cash reserves not needed for current expenses. The vast majority of these funds come from the Social Security and Medicare trust funds, as well as federal civilian and military retirement funds. Not Subject to the Statutory Debt Limit (Other) represents specific federal obligations that are officially exempted by law from the federal debt ceiling. Subject to the Statutory Debt Limit (Other) represents miscellaneous, non-marketable Treasury securities that are primarily specialized federal debt instruments, such as Government Account Series (GAS) securities (which are invested internally by trust funds), State and Local Government Series (SLGS), and various depositary bonds. Total Other Debt represents federal obligations that do not fit into standard marketable securities or typical nonmarketable portfolios.';

COMMENT ON COLUMN treasury.mspd_table_3_nonmarket.security_class3_desc IS 'Tier three of a three-tier hierarchy for categorizing securities. For further information on Government Account Series classification descriptions please visit the Federal Account Symbols and Titles (The FAST Book) linked in the Notes and Known Limitations.';

COMMENT ON COLUMN treasury.mspd_table_3_nonmarket.prior_month_outstanding_amt IS 'Represents the total par (principal amount) of non-marketable securities outstanding at the end of the prior month. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3_nonmarket.current_month_issued_amt IS 'Represents the total par (principal amount) of non-marketable securities issued in the current month. Also includes securities issued by Treasury where Treasury adjusts the par value of the security using the index ratio to reflect inflation compensation on a daily basis. Treasury issues these securities at a discount or premium, and they carry a stated rate of interest, payable semiannually. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3_nonmarket.current_month_redeemed_amt IS 'Represents the total par (principal amount) of non-marketable securities redeemed in the current month. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3_nonmarket.current_month_outstanding_amt IS 'Represents the total par (principal amount) of non-marketable securities outstanding at the end of the current month. All figures are rounded to the nearest million. An asterisk indicates an amount less than $500 thousand.';

COMMENT ON COLUMN treasury.mspd_table_3_nonmarket.maturity_date IS 'The date on which the principal of a security becomes due, and the security stops earning interest.';

COMMENT ON COLUMN treasury.mspd_table_3_nonmarket.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

COMMENT ON COLUMN treasury.mspd_table_3_nonmarket.marks IS 'Amounts printed as an asterisk instead of a number, by column. The Treasury uses it for an amount below $500 thousand; the amount itself is empty here.';

CREATE TABLE IF NOT EXISTS treasury.mspd_table_4 (
	record_date DATE,
	security_class_desc TEXT,
	curr_mth_mil_amt NUMERIC,
	curr_mth_1_yr_ago_mil_amt NUMERIC,
	fy_end_1_yr_ago_mil_amt NUMERIC,
	fy_end_2_yr_ago_mil_amt NUMERIC,
	fy_end_3_yr_ago_mil_amt NUMERIC,
	fy_end_4_yr_ago_mil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.mspd_table_4 IS 'Historical Data. Each row represents the value of securities outstanding by holder of debt for the current month, the same month of the previous fiscal year, and the end of the previous fiscal year.';

COMMENT ON COLUMN treasury.mspd_table_4.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mspd_table_4.security_class_desc IS 'Indicates whether the federal debt is held by the public, intragovernmental holdings, or total public debt outstanding.';

COMMENT ON COLUMN treasury.mspd_table_4.curr_mth_mil_amt IS 'Represents the total par (principal amount) of securities outstanding at the end of the current month. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.mspd_table_4.curr_mth_1_yr_ago_mil_amt IS 'Represents the total par (principal amount) of securities outstanding at the end of the current month a year ago. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.mspd_table_4.fy_end_1_yr_ago_mil_amt IS 'Represents the total par (principal amount) of securities outstanding at the end of the prior fiscal year. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.mspd_table_4.fy_end_2_yr_ago_mil_amt IS 'Represents the total par (principal amount) of securities outstanding at the end of the fiscal year two years ago. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.mspd_table_4.fy_end_3_yr_ago_mil_amt IS 'Represents the total par (principal amount) of securities outstanding at the end of the fiscal year three years ago. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.mspd_table_4.fy_end_4_yr_ago_mil_amt IS 'Represents the total par (principal amount) of securities outstanding at the end of the fiscal year four years ago. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.mspd_table_4.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Statement of the Public Debt where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Statement of the Public Debt and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.mspd_table_5 (
	record_date DATE,
	cusip TEXT,
	security_class1_desc TEXT,
	security_class2_desc TEXT,
	interest_rate_pct NUMERIC,
	maturity_date DATE,
	outstanding_amt NUMERIC,
	portion_unstripped_amt NUMERIC,
	portion_stripped_amt NUMERIC,
	reconstituted_amt NUMERIC,
	src_line_nbr BIGINT
);

CREATE INDEX IF NOT EXISTS mspd_table_5_record_date_idx ON treasury.mspd_table_5 (record_date);

COMMENT ON TABLE treasury.mspd_table_5 IS 'Holdings of Treasury Securities in Stripped Form. Each row represents the value of issued, outstanding, and reconstituted Treasury Securities by CUSIP ID and maturity date as well as the interest rate. A CUSIP is a string of numbers and letters that identifies a security.';

COMMENT ON COLUMN treasury.mspd_table_5.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mspd_table_5.cusip IS 'A unique nine-character combination assigned to the security being announced/auctioned. They are provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association. This column contains the stripped CUSIP while the Security Class 2 Description contains the CORPUS CUSIP.';

COMMENT ON COLUMN treasury.mspd_table_5.security_class1_desc IS 'Tier one of a two-tier hierarchy for categorizing securities. Treasury Notes, Bonds, and Inflation-Protected Securities are stripped, separated into individual components: Principal Component (Corpus/Residue): A zero-coupon security representing the final face-value payment of the original note and Interest Components (Coupons): Individual zero-coupon securities representing each individual, semiannual interest payment of the original note, bond, or inflation-protected security. These separated interest and principal payments are listed individually by CUSIP ID as standalone, zero-coupon bonds.';

COMMENT ON COLUMN treasury.mspd_table_5.security_class2_desc IS 'Tier two of a two-tier hierarchy for categorizing securities. This field includes CUSIP values which are a unique nine-character combination assigned to the security being announced/auctioned. They are provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association. This column contains the CORPUS CUSIP while the CUSIP column contains the stripped CUSIP.';

COMMENT ON COLUMN treasury.mspd_table_5.interest_rate_pct IS 'The annual percentage rate of interest paid on the par amount (or the inflation-adjusted principal) of a specific issue of notes and bonds.';

COMMENT ON COLUMN treasury.mspd_table_5.maturity_date IS 'The date on which the principal of a security becomes due, and the security stops earning interest.';

COMMENT ON COLUMN treasury.mspd_table_5.outstanding_amt IS 'Amount outstanding represents the total par (principal amount) of marketable securities outstanding. The marketable securities include the discount and premium for treasury bills, notes, bonds, FRNs, and TIPS, all of which can be bought and sold in the secondary market at prevailing market prices. All figures are rounded to the nearest thousand.';

COMMENT ON COLUMN treasury.mspd_table_5.portion_unstripped_amt IS 'A strippable registered or book-entry security in which interest payments are not separated from the principal (corpus). All figures are rounded to the nearest thousand.';

COMMENT ON COLUMN treasury.mspd_table_5.portion_stripped_amt IS 'A strippable registered or book-entry security in which interest payments are separated from the principal (corpus). All figures are rounded to the nearest thousand.';

COMMENT ON COLUMN treasury.mspd_table_5.reconstituted_amt IS 'Effective May 1, 1987, securities held in stripped form are eligible for reconstitution to their unstripped form. This is the value of the interest payments, or coupons that have been reattached to the Treasury bond or note in the current month. All figures are rounded to the nearest thousand.';

COMMENT ON COLUMN treasury.mspd_table_5.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Statement of the Public Debt where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Statement of the Public Debt and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.mts_distributed_offsetting_receipts (
	record_date DATE,
	line_cd TEXT,
	classification_desc TEXT,
	aid_cd TEXT,
	a_cd TEXT,
	main_cd TEXT,
	sub_cd TEXT,
	betc_cd TEXT,
	current_month_amt NUMERIC,
	current_ytd_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.mts_distributed_offsetting_receipts IS 'Monthly Distributed Offsetting Receipts. Each row represents the receipt amount for each receipt line item classification and line code, agency identifier, MAIN, SUB, BETC, and the A code, if applicable.';

COMMENT ON COLUMN treasury.mts_distributed_offsetting_receipts.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_distributed_offsetting_receipts.line_cd IS 'Line code values associated with the Monthly Treasury Statement (MTS) line code values.';

COMMENT ON COLUMN treasury.mts_distributed_offsetting_receipts.classification_desc IS 'The classification of the receipt type.';

COMMENT ON COLUMN treasury.mts_distributed_offsetting_receipts.aid_cd IS 'This field is the Agency Identifier. This is a three-digit code that is used in the Central Accounting and Reporting System (CARS) to identify the responsible federal agency.';

COMMENT ON COLUMN treasury.mts_distributed_offsetting_receipts.a_cd IS 'This field is populated if the Treasury Account Symbol (TAS) has no beginning or ending period of availability (POA). This will only be populated with the following values that are applicable to this report (X and F) and is only used by expenditure TAS.';

COMMENT ON COLUMN treasury.mts_distributed_offsetting_receipts.main_cd IS 'This is the four-digit code that identifies the type and purpose of the TAS. This code is based upon the United States Standard General Ledger (USSGL) and is assigned at the time the TAS is established in CARS.';

COMMENT ON COLUMN treasury.mts_distributed_offsetting_receipts.sub_cd IS 'This three-digit code is used to identify a TAS as an available receipt or to further define, at a more granular level (if necessary), a TAS.';

COMMENT ON COLUMN treasury.mts_distributed_offsetting_receipts.betc_cd IS 'BETC is an eight-character code used in the GWA system to indicate the type of activity being reported, such as payments, collections, borrowings, etc.';

COMMENT ON COLUMN treasury.mts_distributed_offsetting_receipts.current_month_amt IS 'Represents either the total receipts, total outlays, the budget deficit/surplus, borrowing from the public, reduction of operating cash, or by other means for the given month. Please note that prior to January 2010 data for Borrowing from the Public, Reduction of Operating Cash, and By Other Means is not readily available.';

COMMENT ON COLUMN treasury.mts_distributed_offsetting_receipts.current_ytd_amt IS 'Amount of receipts, outlays, deficit/surplus, borrowing from the public, reduction of cash, or by other means for the current month.';

COMMENT ON COLUMN treasury.mts_distributed_offsetting_receipts.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.mts_receipts_outlays_deficit_surplus (
	record_date DATE,
	amt_category TEXT,
	mil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.mts_receipts_outlays_deficit_surplus IS 'Monthly Receipts Outlays and Deficit/Surplus Amounts. Each row is the amount of either total receipts, total outlays, the budget deficit/surplus, borrowing from the public, reduction of operating cash, or by other means for a given month.';

COMMENT ON COLUMN treasury.mts_receipts_outlays_deficit_surplus.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_receipts_outlays_deficit_surplus.amt_category IS 'Represents either the total receipts, total outlays, the budget deficit/surplus, borrowing from the public, reduction of operating cash, or by other means for the given month. Please note that prior to January 2010 data for Borrowing from the Public, Reduction of Operating Cash, and By Other Means is not readily available.';

COMMENT ON COLUMN treasury.mts_receipts_outlays_deficit_surplus.mil_amt IS 'Amount of receipts, outlays, deficit/surplus, borrowing from the public, reduction of cash, or by other means for the current month.';

COMMENT ON COLUMN treasury.mts_receipts_outlays_deficit_surplus.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_1 (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	current_month_gross_rcpt_amt NUMERIC,
	current_month_gross_outly_amt NUMERIC,
	current_month_dfct_sur_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_1 IS 'Summary of Receipts, Outlays, and the Deficit/Surplus of the U.S. Government. Each row is the amount of total receipts, total outlays and the budget surplus/deficit for a given month.';

COMMENT ON COLUMN treasury.mts_table_1.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_1.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_1.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_1.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_1.current_month_gross_rcpt_amt IS 'Monies collected by the United States Government for the current month.';

COMMENT ON COLUMN treasury.mts_table_1.current_month_gross_outly_amt IS 'Payments to liquidate an obligation (other than the repayment to the Treasury of debt principal) for the current month.';

COMMENT ON COLUMN treasury.mts_table_1.current_month_dfct_sur_amt IS 'A deficit represents the amount by which outlays exceeds receipts. A surplus represents the amount by which receipts exceeds outlays. A surplus is represented as a negative value in this dataset.';

COMMENT ON COLUMN treasury.mts_table_1.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_1.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_1.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_1.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_1.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_1.record_type_cd IS 'Identifier for the type of data point recorded. MTH = Month, SL = Special Line.';

COMMENT ON COLUMN treasury.mts_table_1.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_1.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_2 (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	current_month_budget_amt NUMERIC,
	current_fytd_budget_amt NUMERIC,
	prior_fytd_budget_amt NUMERIC,
	current_year_budget_est_amt NUMERIC,
	next_year_budget_est_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_2 IS 'Summary of Budget and Off-Budget Results and Financing of the U.S. Government. Each row includes month and fiscal year-to-date totals, the budget estimate for the fiscal year and upcoming fiscal year and the total amount from the comparable prior period year-to-date.';

COMMENT ON COLUMN treasury.mts_table_2.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_2.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_2.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_2.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_2.current_month_budget_amt IS 'Amount for the current month.';

COMMENT ON COLUMN treasury.mts_table_2.current_fytd_budget_amt IS 'Fiscal year to date amount. The federal government''s fiscal year runs from October 1 to September 30 each year.';

COMMENT ON COLUMN treasury.mts_table_2.prior_fytd_budget_amt IS 'Prior fiscal year to date amount. The federal government''s fiscal year runs from October 1 to September 30 each year.';

COMMENT ON COLUMN treasury.mts_table_2.current_year_budget_est_amt IS 'Estimated yearly amounts provided by the Office of Management and Budget for the current fiscal year.';

COMMENT ON COLUMN treasury.mts_table_2.next_year_budget_est_amt IS 'Estimated yearly amounts provided by the Office of Management and Budget for the next fiscal year.';

COMMENT ON COLUMN treasury.mts_table_2.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_2.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_2.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_2.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_2.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_2.record_type_cd IS 'Identifier for the type of data point recorded. SL = Special Line.';

COMMENT ON COLUMN treasury.mts_table_2.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_2.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_3 (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	current_month_rcpt_outly_amt NUMERIC,
	current_fytd_rcpt_outly_amt NUMERIC,
	prior_fytd_rcpt_outly_amt NUMERIC,
	current_year_budget_est_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_3 IS 'Summary of Receipts and Outlays of the U.S. Government. Each row includes month and fiscal year-to-date totals, the comparable prior period fiscal year-to-date total and the budgeted amount estimated for the fiscal year.';

COMMENT ON COLUMN treasury.mts_table_3.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_3.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_3.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_3.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_3.current_month_rcpt_outly_amt IS 'Amount for the current month.';

COMMENT ON COLUMN treasury.mts_table_3.current_fytd_rcpt_outly_amt IS 'Fiscal year to date amount. The federal government''s fiscal year runs from October 1 to September 30 each year.';

COMMENT ON COLUMN treasury.mts_table_3.prior_fytd_rcpt_outly_amt IS 'Prior fiscal year to date amount. The federal government''s fiscal year runs from October 1 to September 30 each year.';

COMMENT ON COLUMN treasury.mts_table_3.current_year_budget_est_amt IS 'Estimated yearly amounts provided by the Office of Management and Budget for the current fiscal year.';

COMMENT ON COLUMN treasury.mts_table_3.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_3.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_3.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_3.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_3.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_3.record_type_cd IS 'Identifier for the type of data point recorded. A = Agency, C = Chapter, P = Program, RSG = Receipt Source Group, SL = Special Line, SLB = Special Line Bolded, UORG = Undistributed Offsetting Receipts Group.';

COMMENT ON COLUMN treasury.mts_table_3.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_3.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_4 (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	current_month_gross_rcpt_amt NUMERIC,
	current_month_refund_amt NUMERIC,
	current_month_net_rcpt_amt NUMERIC,
	current_fytd_gross_rcpt_amt NUMERIC,
	current_fytd_refund_amt NUMERIC,
	current_fytd_net_rcpt_amt NUMERIC,
	prior_fytd_gross_rcpt_amt NUMERIC,
	prior_fytd_refund_amt NUMERIC,
	prior_fytd_net_rcpt_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_4 IS 'Receipts of the U.S. Government. Each row includes the gross receipts, refunds and net receipts for the month, the fiscal year-to-date and the prior fiscal year-to-date for specific categories of governmental receipts.';

COMMENT ON COLUMN treasury.mts_table_4.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_4.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_4.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_4.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_4.current_month_gross_rcpt_amt IS 'The total amount received by the United States Government without regard to refunds or other offsets, for the month.';

COMMENT ON COLUMN treasury.mts_table_4.current_month_refund_amt IS 'The return of excess payments to or by the Government for the month.';

COMMENT ON COLUMN treasury.mts_table_4.current_month_net_rcpt_amt IS 'The total amount received by the United States Government after refunds or other offsets, for the month.';

COMMENT ON COLUMN treasury.mts_table_4.current_fytd_gross_rcpt_amt IS 'The fiscal year to date total amount received by the United States Government without regard to refunds or other offsets.';

COMMENT ON COLUMN treasury.mts_table_4.current_fytd_refund_amt IS 'The fiscal year to date return of excess payments to or by the Government.';

COMMENT ON COLUMN treasury.mts_table_4.current_fytd_net_rcpt_amt IS 'The fiscal year to date total amount received by the United States Government after refunds or other offsets.';

COMMENT ON COLUMN treasury.mts_table_4.prior_fytd_gross_rcpt_amt IS 'The prior fiscal year to date total amount received by the United States Government without regard to refunds or other offsets.';

COMMENT ON COLUMN treasury.mts_table_4.prior_fytd_refund_amt IS 'The prior fiscal year to date return of excess payments to or by the Government.';

COMMENT ON COLUMN treasury.mts_table_4.prior_fytd_net_rcpt_amt IS 'The prior fiscal year to date total amount received by the United States Government after refunds or other offsets.';

COMMENT ON COLUMN treasury.mts_table_4.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_4.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_4.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_4.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_4.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_4.record_type_cd IS 'Identifier for the type of data point recorded. RSG = Receipt Source Group, SL = Special Line, SRS = Sub Receipt Source.';

COMMENT ON COLUMN treasury.mts_table_4.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_4.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_5 (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	current_month_gross_outly_amt NUMERIC,
	current_month_app_rcpt_amt NUMERIC,
	current_month_net_outly_amt NUMERIC,
	current_fytd_gross_outly_amt NUMERIC,
	current_fytd_app_rcpt_amt NUMERIC,
	current_fytd_net_outly_amt NUMERIC,
	prior_fytd_gross_outly_amt NUMERIC,
	prior_fytd_app_rcpt_amt NUMERIC,
	prior_fytd_net_outly_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

CREATE INDEX IF NOT EXISTS mts_table_5_record_date_idx ON treasury.mts_table_5 (record_date);

COMMENT ON TABLE treasury.mts_table_5 IS 'Outlays of the U.S. Government. Each row includes the total amount of gross outlays, applicable receipts and net outlays for the month, the fiscal year-to-date and the prior fiscal year-to-date for various programs within the Federal Program Agencies.';

COMMENT ON COLUMN treasury.mts_table_5.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_5.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_5.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_5.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_5.current_month_gross_outly_amt IS 'The total amount of expenditures by the United States Government without regard to offsetting amounts, for the month.';

COMMENT ON COLUMN treasury.mts_table_5.current_month_app_rcpt_amt IS 'Transactions that offset outlays for a given federal agency or program, for the month. App stands for applicable.';

COMMENT ON COLUMN treasury.mts_table_5.current_month_net_outly_amt IS 'The total amount of expenditures by the United States Government after offsetting amounts, for the month.';

COMMENT ON COLUMN treasury.mts_table_5.current_fytd_gross_outly_amt IS 'The fiscal year to date amount of expenditures by the United States Government without regard to offsetting amounts.';

COMMENT ON COLUMN treasury.mts_table_5.current_fytd_app_rcpt_amt IS 'The fiscal year to date transactions that offset outlays for a given federal agency or program. App stands for applicable.';

COMMENT ON COLUMN treasury.mts_table_5.current_fytd_net_outly_amt IS 'The fiscal year to date amount of expenditures by the United States Government after offsetting amounts.';

COMMENT ON COLUMN treasury.mts_table_5.prior_fytd_gross_outly_amt IS 'The prior fiscal year to date amount of expenditures by the United States Government without regard to offsetting amounts.';

COMMENT ON COLUMN treasury.mts_table_5.prior_fytd_app_rcpt_amt IS 'The prior fiscal year to date transactions that offset outlays for a given federal agency or program. App stands for applicable.';

COMMENT ON COLUMN treasury.mts_table_5.prior_fytd_net_outly_amt IS 'The prior fiscal year to date amount of expenditures by the United States Government after offsetting amounts.';

COMMENT ON COLUMN treasury.mts_table_5.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_5.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_5.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_5.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_5.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_5.record_type_cd IS 'Identifier for the type of data point recorded. A = Agency, B = Bureau, BG = Bureau Group, C = Chapter, P = Program, SL = Special Line, UOR = Undistributed Offsetting Receipts, UORG = Undistributed Offsetting Receipts Group.';

COMMENT ON COLUMN treasury.mts_table_5.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_5.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_5m (
	record_date DATE,
	classification_id TEXT,
	classification_desc TEXT,
	curr_fytd_rcpt_offset_amt NUMERIC,
	prior_fytd_rcpt_offset_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_5m IS 'Receipts Offset Against Outlays. Each row includes the current fiscal year to date amount of receipts offset against outlays and over the comparable period for the prior fiscal year by its classification.';

COMMENT ON COLUMN treasury.mts_table_5m.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_5m.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_5m.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_5m.curr_fytd_rcpt_offset_amt IS 'The offsetting receipt amounts against outlays for the current fiscal year to date.';

COMMENT ON COLUMN treasury.mts_table_5m.prior_fytd_rcpt_offset_amt IS 'The offsetting receipt amounts against outlays for the prior fiscal year to date.';

COMMENT ON COLUMN treasury.mts_table_5m.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_5m.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

COMMENT ON COLUMN treasury.mts_table_5m.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_5m.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_5m.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_5m.record_type_cd IS 'Identifier for the type of data point recorded. A = Agency, B = Bureau, BG = Bureau Group, C = Chapter, P = Program, SL = Special Line, UOR = Undistributed Offsetting Receipts, UORG = Undistributed Offsetting Receipts Group.';

COMMENT ON COLUMN treasury.mts_table_5m.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_5m.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_6 (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	current_month_net_txn_amt NUMERIC,
	fytd_net_txn_amt NUMERIC,
	prior_fytd_net_txn_amt NUMERIC,
	begin_year_acct_bal_amt NUMERIC,
	begin_month_acct_bal_amt NUMERIC,
	close_month_acct_bal_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_6 IS 'Means of Financing the Deficit or Disposition of Surplus by the U.S. Government. Each row includes the net transactions and account balances for the various sources used to finance the deficit or dispose of a surplus.';

COMMENT ON COLUMN treasury.mts_table_6.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_6.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_6.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_6.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_6.current_month_net_txn_amt IS 'The total amount of transactional activity for the month for an account.';

COMMENT ON COLUMN treasury.mts_table_6.fytd_net_txn_amt IS 'The total amount of transactional activity for the fiscal year for an account.';

COMMENT ON COLUMN treasury.mts_table_6.prior_fytd_net_txn_amt IS 'The total amount of transactional activity for the prior fiscal year for an account.';

COMMENT ON COLUMN treasury.mts_table_6.begin_year_acct_bal_amt IS 'The opening balance for an account for the fiscal year.';

COMMENT ON COLUMN treasury.mts_table_6.begin_month_acct_bal_amt IS 'The opening balance for an account for the current month.';

COMMENT ON COLUMN treasury.mts_table_6.close_month_acct_bal_amt IS 'The closing balance for an account for the current month.';

COMMENT ON COLUMN treasury.mts_table_6.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_6.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_6.record_type_cd IS 'Identifier for the type of data point recorded. GL = General Ledger.';

COMMENT ON COLUMN treasury.mts_table_6.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_6.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_6a (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	current_month_excess_amt NUMERIC,
	fytd_excess_amt NUMERIC,
	prior_fytd_excess_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_6a IS 'Analysis of Change in Excess of Liabilities of the U.S. Government. Each row includes totals for the month, fiscal year-to-date, and prior fiscal year-to-date for certain transaction types related to the change in excess of liabilities for the time periods shown.';

COMMENT ON COLUMN treasury.mts_table_6a.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_6a.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_6a.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_6a.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_6a.current_month_excess_amt IS 'Change in excess of liabilities this month.';

COMMENT ON COLUMN treasury.mts_table_6a.fytd_excess_amt IS 'Change in excess of liabilities fiscal year to date.';

COMMENT ON COLUMN treasury.mts_table_6a.prior_fytd_excess_amt IS 'Change in excess of liabilities prior fiscal year to date.';

COMMENT ON COLUMN treasury.mts_table_6a.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6a.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_6a.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6a.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6a.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_6a.record_type_cd IS 'Identifier for the type of data point recorded. GL = General Ledger.';

COMMENT ON COLUMN treasury.mts_table_6a.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_6a.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_6b (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	current_month_net_txn_amt NUMERIC,
	fytd_net_txn_amt NUMERIC,
	prior_fytd_net_txn_amt NUMERIC,
	begin_year_acct_bal_amt NUMERIC,
	begin_month_acct_bal_amt NUMERIC,
	close_month_acct_bal_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_6b IS 'Securities Issued by Federal Agencies Under Special Financing Authorities. Each row includes the net transactions reported for the month, fiscal year-to-date, and prior fiscal year-to-date. The row also includes the account balance for the beginning of the fiscal year and the accounting month and the closing balance for the accounting month. The activity shown is for agency securities and the issuing federal agency.';

COMMENT ON COLUMN treasury.mts_table_6b.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_6b.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_6b.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_6b.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_6b.current_month_net_txn_amt IS 'The total amount of transactional activity for the month for an account.';

COMMENT ON COLUMN treasury.mts_table_6b.fytd_net_txn_amt IS 'The total amount of transactional activity for the fiscal year for an account.';

COMMENT ON COLUMN treasury.mts_table_6b.prior_fytd_net_txn_amt IS 'The total amount of transactional activity for the prior fiscal year for an account.';

COMMENT ON COLUMN treasury.mts_table_6b.begin_year_acct_bal_amt IS 'The opening balance for an account for the fiscal year.';

COMMENT ON COLUMN treasury.mts_table_6b.begin_month_acct_bal_amt IS 'The opening balance for an account for the current month.';

COMMENT ON COLUMN treasury.mts_table_6b.close_month_acct_bal_amt IS 'The closing balance for an account for the current month.';

COMMENT ON COLUMN treasury.mts_table_6b.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6b.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_6b.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6b.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6b.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_6b.record_type_cd IS 'Identifier for the type of data point recorded. C = Chapter, SG = Schedule 3 Group, SL = Special Line.';

COMMENT ON COLUMN treasury.mts_table_6b.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_6b.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_6c (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	current_month_net_txn_amt NUMERIC,
	fytd_net_txn_amt NUMERIC,
	prior_fytd_net_txn_amt NUMERIC,
	begin_year_acct_bal_amt NUMERIC,
	begin_month_acct_bal_amt NUMERIC,
	close_month_acct_bal_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_6c IS 'Federal Agency Borrowing Financed Through the Issue of Treasury Securities. Each row includes the transactions reported for the month, fiscal year-to-date, and prior fiscal year-to-date. The row also includes the account balance for the beginning of the fiscal year and the accounting month and the closing balance for the accounting month. The activity shown is for all agency programs that borrow from the United States Treasury or the Federal Financing Bank.';

COMMENT ON COLUMN treasury.mts_table_6c.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_6c.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_6c.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_6c.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_6c.current_month_net_txn_amt IS 'The total amount of transactional activity for the month for an account.';

COMMENT ON COLUMN treasury.mts_table_6c.fytd_net_txn_amt IS 'The total amount of transactional activity for the fiscal year for an account.';

COMMENT ON COLUMN treasury.mts_table_6c.prior_fytd_net_txn_amt IS 'The total amount of transactional activity for the prior fiscal year for an account.';

COMMENT ON COLUMN treasury.mts_table_6c.begin_year_acct_bal_amt IS 'The opening balance for an account for the fiscal year.';

COMMENT ON COLUMN treasury.mts_table_6c.begin_month_acct_bal_amt IS 'The opening balance for an account for the current month.';

COMMENT ON COLUMN treasury.mts_table_6c.close_month_acct_bal_amt IS 'The closing balance for an account for the current month.';

COMMENT ON COLUMN treasury.mts_table_6c.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6c.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_6c.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6c.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6c.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_6c.record_type_cd IS 'Identifier for the type of data point recorded. A = Agency, B = Bureau, BL = Business Line, C = Chapter, P = Program.';

COMMENT ON COLUMN treasury.mts_table_6c.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_6c.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_6d (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	current_month_net_txn_amt NUMERIC,
	fytd_net_txn_amt NUMERIC,
	prior_fytd_net_txn_amt NUMERIC,
	begin_year_acct_bal_amt NUMERIC,
	begin_month_acct_bal_amt NUMERIC,
	close_month_acct_bal_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_6d IS 'Investments of Federal Government Accounts in Federal Securities. Each row includes the net purchase or sales of Government Account Series (GAS) securities for the month, fiscal year-to-date, and prior fiscal year-to-date. The row also includes the total dollar amount of securities held for the beginning of the fiscal year and the beginning and ending of the account month. Each row shows the holding agency/program or trust fund of the GAS securities.';

COMMENT ON COLUMN treasury.mts_table_6d.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_6d.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_6d.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_6d.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_6d.current_month_net_txn_amt IS 'The total amount of transactional activity for the month for an account.';

COMMENT ON COLUMN treasury.mts_table_6d.fytd_net_txn_amt IS 'The total amount of transactional activity for the fiscal year for an account.';

COMMENT ON COLUMN treasury.mts_table_6d.prior_fytd_net_txn_amt IS 'The total amount of transactional activity for the prior fiscal year for an account.';

COMMENT ON COLUMN treasury.mts_table_6d.begin_year_acct_bal_amt IS 'The opening balance for an account for the fiscal year.';

COMMENT ON COLUMN treasury.mts_table_6d.begin_month_acct_bal_amt IS 'The opening balance for an account for the current month.';

COMMENT ON COLUMN treasury.mts_table_6d.close_month_acct_bal_amt IS 'The closing balance for an account for the current month.';

COMMENT ON COLUMN treasury.mts_table_6d.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6d.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_6d.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6d.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6d.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_6d.record_type_cd IS 'Identifier for the type of data point recorded. A = Agency, B = Bureau, C = Chapter, FT = Fund Type, P = Program, SL = Special Line.';

COMMENT ON COLUMN treasury.mts_table_6d.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_6d.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_6e (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	current_month_net_txn_amt NUMERIC,
	fytd_net_txn_amt NUMERIC,
	prior_fytd_net_txn_amt NUMERIC,
	begin_year_acct_bal_amt NUMERIC,
	begin_month_acct_bal_amt NUMERIC,
	close_month_acct_bal_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_6e IS 'Guaranteed and Direct Loan Financing, Net Activity. Each row includes the net transactions reported for the month, fiscal year-to-date, and prior fiscal year-to-date. The row also includes the account balance for the beginning of the fiscal year and the accounting month and the closing balance for the accounting month. Each row represents a distinct federal credit program.';

COMMENT ON COLUMN treasury.mts_table_6e.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_6e.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_6e.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_6e.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_6e.current_month_net_txn_amt IS 'The total amount of transactional activity for the month for an account.';

COMMENT ON COLUMN treasury.mts_table_6e.fytd_net_txn_amt IS 'The total amount of transactional activity for the fiscal year for an account.';

COMMENT ON COLUMN treasury.mts_table_6e.prior_fytd_net_txn_amt IS 'The total amount of transactional activity for the prior fiscal year for an account.';

COMMENT ON COLUMN treasury.mts_table_6e.begin_year_acct_bal_amt IS 'The opening balance for an account for the fiscal year.';

COMMENT ON COLUMN treasury.mts_table_6e.begin_month_acct_bal_amt IS 'The opening balance for an account for the current month.';

COMMENT ON COLUMN treasury.mts_table_6e.close_month_acct_bal_amt IS 'The closing balance for an account for the current month.';

COMMENT ON COLUMN treasury.mts_table_6e.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6e.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_6e.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6e.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_6e.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_6e.record_type_cd IS 'Identifier for the type of data point recorded. A = Agency, B = Bureau, C = Chapter, FI = Financial Indicator, P = Program.';

COMMENT ON COLUMN treasury.mts_table_6e.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_6e.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_7 (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	oct_rcpt_outly_amt NUMERIC,
	nov_rcpt_outly_amt NUMERIC,
	dec_rcpt_outly_amt NUMERIC,
	jan_rcpt_outly_amt NUMERIC,
	feb_rcpt_outly_amt NUMERIC,
	mar_rcpt_outly_amt NUMERIC,
	apr_rcpt_outly_amt NUMERIC,
	may_rcpt_outly_amt NUMERIC,
	jun_rcpt_outly_amt NUMERIC,
	jul_rcpt_outly_amt NUMERIC,
	aug_rcpt_outly_amt NUMERIC,
	sep_rcpt_outly_amt NUMERIC,
	current_fytd_rcpt_outly_amt NUMERIC,
	prior_fytd_rcpt_outly_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_7 IS 'Receipts and Outlays of the U.S. Government by Month. Each row on the table is the total of the type of receipt or total outlay by agencies/programs for each month of the fiscal year.';

COMMENT ON COLUMN treasury.mts_table_7.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_7.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_7.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_7.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_7.oct_rcpt_outly_amt IS 'Amount of receipts or outlays for October.';

COMMENT ON COLUMN treasury.mts_table_7.nov_rcpt_outly_amt IS 'Amount of receipts or outlays for November.';

COMMENT ON COLUMN treasury.mts_table_7.dec_rcpt_outly_amt IS 'Amount of receipts or outlays for December.';

COMMENT ON COLUMN treasury.mts_table_7.jan_rcpt_outly_amt IS 'Amount of receipts or outlays for January.';

COMMENT ON COLUMN treasury.mts_table_7.feb_rcpt_outly_amt IS 'Amount of receipts or outlays for February.';

COMMENT ON COLUMN treasury.mts_table_7.mar_rcpt_outly_amt IS 'Amount of receipts or outlays for March.';

COMMENT ON COLUMN treasury.mts_table_7.apr_rcpt_outly_amt IS 'Amount of receipts or outlays for April.';

COMMENT ON COLUMN treasury.mts_table_7.may_rcpt_outly_amt IS 'Amount of receipts or outlays for May.';

COMMENT ON COLUMN treasury.mts_table_7.jun_rcpt_outly_amt IS 'Amount of receipts or outlays for June.';

COMMENT ON COLUMN treasury.mts_table_7.jul_rcpt_outly_amt IS 'Amount of receipts or outlays for July.';

COMMENT ON COLUMN treasury.mts_table_7.aug_rcpt_outly_amt IS 'Amount of receipts or outlays for August.';

COMMENT ON COLUMN treasury.mts_table_7.sep_rcpt_outly_amt IS 'Amount of receipts or outlays for September.';

COMMENT ON COLUMN treasury.mts_table_7.current_fytd_rcpt_outly_amt IS 'Amount of receipts or outlays for the fiscal year to date.';

COMMENT ON COLUMN treasury.mts_table_7.prior_fytd_rcpt_outly_amt IS 'Amount of receipts or outlays for the prior fiscal year to date.';

COMMENT ON COLUMN treasury.mts_table_7.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_7.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_7.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_7.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_7.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_7.record_type_cd IS 'Identifier for the type of data point recorded. A = Agency, B = Bureau, C = Chapter, P = Program, RSG = Receipt Source Group, SL = Special Line, SLI = Special Line - Italics, UORG = Undistributed Offsetting Receipts Group.';

COMMENT ON COLUMN treasury.mts_table_7.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_7.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_8 (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	current_month_rcpt_amt NUMERIC,
	current_month_outly_amt NUMERIC,
	current_month_excess_amt NUMERIC,
	fytd_rcpt_amt NUMERIC,
	fytd_outly_amt NUMERIC,
	fytd_excess_amt NUMERIC,
	begin_year_acct_bal_amt NUMERIC,
	begin_month_acct_bal_amt NUMERIC,
	close_month_acct_bal_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_8 IS 'Trust Fund Impact on Budget Results and Investment Holdings. Each row on the table represents the activity for a specific federal trust fund, if applicable, or for all other trust funds.';

COMMENT ON COLUMN treasury.mts_table_8.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_8.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_8.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_8.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_8.current_month_rcpt_amt IS 'Amount of receipts for the month to a fund that is designated as a trust fund.';

COMMENT ON COLUMN treasury.mts_table_8.current_month_outly_amt IS 'Amount of outlays for the month from a fund that is designated as a trust fund.';

COMMENT ON COLUMN treasury.mts_table_8.current_month_excess_amt IS 'Difference between the receipts and outlays for a trust fund for the month.';

COMMENT ON COLUMN treasury.mts_table_8.fytd_rcpt_amt IS 'Fiscal year to date amount of receipts to a fund that is designated as a trust fund.';

COMMENT ON COLUMN treasury.mts_table_8.fytd_outly_amt IS 'Fiscal year to date amount of outlays from a fund that is designated as a trust fund.';

COMMENT ON COLUMN treasury.mts_table_8.fytd_excess_amt IS 'Fiscal year to date difference between the receipts and outlays for a trust fund.';

COMMENT ON COLUMN treasury.mts_table_8.begin_year_acct_bal_amt IS 'The opening balance for a trust fund for the fiscal year.';

COMMENT ON COLUMN treasury.mts_table_8.begin_month_acct_bal_amt IS 'The opening balance for a trust fund for the current month.';

COMMENT ON COLUMN treasury.mts_table_8.close_month_acct_bal_amt IS 'The closing balance for a trust fund for the current month.';

COMMENT ON COLUMN treasury.mts_table_8.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_8.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_8.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_8.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_8.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_8.record_type_cd IS 'Identifier for the type of data point recorded. PG = Program Group, PGD = Program Group - with an underline below, SL = Special Line, SLD = Special Line - line below (down), SLU = Special Line - Line above (up).';

COMMENT ON COLUMN treasury.mts_table_8.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_8.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_9 (
	record_date DATE,
	parent_id TEXT,
	classification_id TEXT,
	classification_desc TEXT,
	current_month_rcpt_outly_amt NUMERIC,
	current_fytd_rcpt_outly_amt NUMERIC,
	prior_fytd_rcpt_outly_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	data_type_cd TEXT,
	record_type_cd TEXT,
	sequence_level_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_9 IS 'Summary of Receipts by Source, and Outlays by Function of the U.S. Government. Each row includes the month and fiscal year-to-date totals, the comparable prior period fiscal year-to-date total and the budgeted amount estimated for the fiscal year.';

COMMENT ON COLUMN treasury.mts_table_9.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_9.parent_id IS 'Identifies which record the classification_id belongs to in the hierarchy.';

COMMENT ON COLUMN treasury.mts_table_9.classification_id IS 'Unique identifier for a particular data point. This ID changes each time the MTS is published. The value is never repeated or reused.';

COMMENT ON COLUMN treasury.mts_table_9.classification_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_9.current_month_rcpt_outly_amt IS 'Amount of receipts or outlays for the current month.';

COMMENT ON COLUMN treasury.mts_table_9.current_fytd_rcpt_outly_amt IS 'Amount of receipts or outlays for the fiscal year to date.';

COMMENT ON COLUMN treasury.mts_table_9.prior_fytd_rcpt_outly_amt IS 'Amount of receipts or outlays for the prior fiscal year to date.';

COMMENT ON COLUMN treasury.mts_table_9.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_9.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_9.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_9.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_9.data_type_cd IS 'Identifier for the specificity of the underlying data point. D = Detail Record, S = Sub-header, T = Total.';

COMMENT ON COLUMN treasury.mts_table_9.record_type_cd IS 'Identifier for the type of data point recorded. F = Function, RSG = Receipt Source Group, SL = Special Line.';

COMMENT ON COLUMN treasury.mts_table_9.sequence_level_nbr IS 'Sequence_level_nbr is an identifier used to represent hierarchies within data.';

COMMENT ON COLUMN treasury.mts_table_9.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.mts_table_9_outlays_functions_subfunctions (
	record_date DATE,
	function_desc TEXT,
	sub_function_desc TEXT,
	current_month_outly_amt NUMERIC,
	current_fytd_outly_amt NUMERIC,
	prior_fytd_outly_amt NUMERIC,
	table_nbr TEXT,
	src_line_nbr BIGINT,
	print_order_nbr TEXT,
	line_code_nbr TEXT,
	sequence_number_cd TEXT
);

COMMENT ON TABLE treasury.mts_table_9_outlays_functions_subfunctions IS 'Summary of Outlays by Function and Subfunction of the U.S. Government. Each outlay row includes the month and fiscal year-to-date totals, the comparable prior period fiscal year-to-date total and the budgeted amount estimated for the fiscal year categorized by function and sub function descriptions.';

COMMENT ON COLUMN treasury.mts_table_9_outlays_functions_subfunctions.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.mts_table_9_outlays_functions_subfunctions.function_desc IS 'A more detailed description for the recorded data point.';

COMMENT ON COLUMN treasury.mts_table_9_outlays_functions_subfunctions.sub_function_desc IS 'The sub-function further breaks down the classification description (function) into more detailed line items.';

COMMENT ON COLUMN treasury.mts_table_9_outlays_functions_subfunctions.current_month_outly_amt IS 'Amount of outlays for the current month.';

COMMENT ON COLUMN treasury.mts_table_9_outlays_functions_subfunctions.current_fytd_outly_amt IS 'Amount of outlays for the fiscal year to date.';

COMMENT ON COLUMN treasury.mts_table_9_outlays_functions_subfunctions.prior_fytd_outly_amt IS 'Amount of outlays for the prior fiscal year to date.';

COMMENT ON COLUMN treasury.mts_table_9_outlays_functions_subfunctions.table_nbr IS 'The corresponding table number in the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_9_outlays_functions_subfunctions.src_line_nbr IS 'Indicates the row of the corresponding table on the Monthly Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Monthly Treasury Statement and in understanding potential hierarchies within the table.';

COMMENT ON COLUMN treasury.mts_table_9_outlays_functions_subfunctions.print_order_nbr IS 'A sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_9_outlays_functions_subfunctions.line_code_nbr IS 'Similar to print_order_nbr, line_code_nbr is a sequence for recreating the table structure as seen on the Monthly Treasury Statement.';

COMMENT ON COLUMN treasury.mts_table_9_outlays_functions_subfunctions.sequence_number_cd IS 'A more detailed identifier used to represent hierarchies within data. Similar to print_order_nbr, sequence_number_cd can be used to structure the data in a similar format to the Monthly Treasury Statement.';

CREATE TABLE IF NOT EXISTS treasury.net_position (
	record_date DATE,
	stmt_fiscal_year SMALLINT,
	restmt_flag TEXT,
	account_desc TEXT,
	line_item_desc TEXT,
	non_dedicated_funds_bil_amt NUMERIC,
	dedicated_funds_bil_amt NUMERIC,
	eliminations_bil_amt NUMERIC,
	consolidated_bil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.net_position IS 'Statements of Operations and Changes in Net Position. Each row represents the non-dedicated collections and dedicated collections funds, eliminations, and consolidated amounts in billions for the associated Line Item Description in a given fiscal year.';

COMMENT ON COLUMN treasury.net_position.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.net_position.stmt_fiscal_year IS 'The fiscal year of the Statement. The federal government fiscal year runs from October 1 to September 30. For restatements, the year will be the previous fiscal year compared to the record_fiscal_year.';

COMMENT ON COLUMN treasury.net_position.restmt_flag IS 'Either a Y denoting that the line item is a restatement or a N denoting that the line item is the original.';

COMMENT ON COLUMN treasury.net_position.account_desc IS 'Either a revenue, net cost, other, or net position line item. Revenues are inflows of resources to the government, and net costs are outflows. Line items categorized as other are intra-governmental transfers, unmatched transactions and balances, and the final net operating cost or revenue (see Notes & Known Limitations for details). Net position is the residual difference between assets and liabilities and is the cumulative results of operations since inception. The change in net position between the beginning and end of the fiscal year is a sum of adjustments to beginning net position and net operating cost or revenue.';

COMMENT ON COLUMN treasury.net_position.line_item_desc IS 'Description of revenue, net cost, other, or net position line item.';

COMMENT ON COLUMN treasury.net_position.non_dedicated_funds_bil_amt IS 'Amount of combined funds other than those from dedicated collections for the line item in the fiscal year associated with record_date.';

COMMENT ON COLUMN treasury.net_position.dedicated_funds_bil_amt IS 'Amount of combined funds from dedicated collections for the line item in the fiscal year associated with record_date.';

COMMENT ON COLUMN treasury.net_position.eliminations_bil_amt IS 'Amounts recorded during consolidation as part of standard accounting practices to offset intra-governmental transactions. This field is only relevant for intra-governmental, total revenue, and net cost line items.';

COMMENT ON COLUMN treasury.net_position.consolidated_bil_amt IS 'Consolidated amount for the line item in the fiscal year associated with record_date, calculated as sum of non-dedicated funds, dedicated funds, and eliminations';

COMMENT ON COLUMN treasury.net_position.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.nuclear_waste_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.nuclear_waste_fund_results IS 'Nuclear Waste Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.nuclear_waste_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.nuclear_waste_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.nuclear_waste_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.nuclear_waste_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.nuclear_waste_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.nuclear_waste_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.nuclear_waste_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.nuclear_waste_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.ofs1_distribution_federal_securities (
	record_date DATE,
	end_fiscal_year_or_month DATE,
	securities_classification TEXT,
	investors_classification TEXT,
	issues_type TEXT,
	securities_mil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.ofs1_distribution_federal_securities IS 'OFS-1 - Distribution of Federal Securities by Class of Investors and Type of Issues. Each row represents the federal securities amount for each securities classification by month.';

COMMENT ON COLUMN treasury.ofs1_distribution_federal_securities.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.ofs1_distribution_federal_securities.end_fiscal_year_or_month IS 'The end of fiscal year or month of reporting date.';

COMMENT ON COLUMN treasury.ofs1_distribution_federal_securities.securities_classification IS 'The federal securities classification.';

COMMENT ON COLUMN treasury.ofs1_distribution_federal_securities.investors_classification IS 'The classification of investors holding federal securities.';

COMMENT ON COLUMN treasury.ofs1_distribution_federal_securities.issues_type IS 'The type of federal securities issued.';

COMMENT ON COLUMN treasury.ofs1_distribution_federal_securities.securities_mil_amt IS 'The federal securities amount issued in millions of dollars.';

COMMENT ON COLUMN treasury.ofs1_distribution_federal_securities.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.ofs2_estimated_ownership_treasury_securities (
	record_date DATE,
	end_of_month DATE,
	securities_owner TEXT,
	securities_bil_amt NUMERIC
);

COMMENT ON TABLE treasury.ofs2_estimated_ownership_treasury_securities IS 'OFS-2 - Estimated Ownership of U.S. Treasury Securities. Each row represents the estimated ownership amount of U.S. Treasury securities by end of month.';

COMMENT ON COLUMN treasury.ofs2_estimated_ownership_treasury_securities.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.ofs2_estimated_ownership_treasury_securities.end_of_month IS 'The end of month of reporting date.';

COMMENT ON COLUMN treasury.ofs2_estimated_ownership_treasury_securities.securities_owner IS 'The owner category of Treasury securities.';

COMMENT ON COLUMN treasury.ofs2_estimated_ownership_treasury_securities.securities_bil_amt IS 'The amount of Treasury securities in billions of dollars.';

CREATE TABLE IF NOT EXISTS treasury.oil_spill_liability_trust_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	fiscal_year_expected_mil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.oil_spill_liability_trust_fund_expected IS 'Oil Spill Liability Trust Fund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_expected.fiscal_year_expected_mil_amt IS 'Amount associated with Line Item Description Or Code. (in Millions)';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.oil_spill_liability_trust_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.oil_spill_liability_trust_fund_results IS 'Oil Spill Liability Trust Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.oil_spill_liability_trust_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.operating_cash_balance (
	record_date DATE,
	account_type TEXT,
	close_today_bal NUMERIC,
	open_today_bal NUMERIC,
	open_month_bal NUMERIC,
	open_fiscal_year_bal NUMERIC,
	table_nbr TEXT,
	table_nm TEXT,
	sub_table_name TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.operating_cash_balance IS 'Operating Cash Balance. Each row represents the closing balance of the Treasury General Account for the record_date and opening balances for the day, month, and fiscal year.';

COMMENT ON COLUMN treasury.operating_cash_balance.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.operating_cash_balance.account_type IS 'The type of account with an operating cash balance.';

COMMENT ON COLUMN treasury.operating_cash_balance.close_today_bal IS 'The closing balance at the end of business for the day. All figures are rounded to the nearest million. Null values contained within this field are due to DTS structure changes which occurred in April 2022.';

COMMENT ON COLUMN treasury.operating_cash_balance.open_today_bal IS 'The opening balance at the start of business for the day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.operating_cash_balance.open_month_bal IS 'The opening balance at the start of business on the first day of the month. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.operating_cash_balance.open_fiscal_year_bal IS 'The opening balance at the start of business on the first day of the fiscal year. The federal government''s fiscal year starts October 1 and ends September 30. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.operating_cash_balance.table_nbr IS 'The corresponding table number in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.operating_cash_balance.table_nm IS 'The name of the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.operating_cash_balance.sub_table_name IS 'Additional detail about the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.operating_cash_balance.src_line_nbr IS 'Indicates the row of the corresponding table on the Daily Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Daily Treasury Statement and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.patient_outcomes_trust_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.patient_outcomes_trust_fund_expected IS 'Patient Centered Outcomes Research Trust Fund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_expected.fiscal_year_expected_thous_amt IS 'Amount associated with Line Item Description Or Code. (in Thousands)';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.patient_outcomes_trust_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.patient_outcomes_trust_fund_results IS 'Patient Centered Outcomes Research Trust Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.patient_outcomes_trust_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.pdo1_offerings_regular_weekly_treasury_bills (
	record_date DATE,
	issue_date DATE,
	maturity_date DATE,
	days_to_maturity BIGINT,
	bids_tendered_mil_amt NUMERIC,
	bids_acc_total_mil_amt NUMERIC,
	bids_acc_comp_basis_mil_amt NUMERIC,
	bids_acc_noncomp_basis_mil_amt NUMERIC,
	high_price_per_hundred NUMERIC,
	high_discount_rate NUMERIC,
	high_investment_rate NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.pdo1_offerings_regular_weekly_treasury_bills IS 'PDO-1 - Offerings of Regular Weekly Treasury Bills. Each row represents Treasury bills issued by maturity with high rates on accepted tenders and the dollar value of total bids are presented, with the dollar value of awards made on both competitive and noncompetitive basis.';

COMMENT ON COLUMN treasury.pdo1_offerings_regular_weekly_treasury_bills.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.pdo1_offerings_regular_weekly_treasury_bills.issue_date IS 'The date that the Treasury bills were issued.';

COMMENT ON COLUMN treasury.pdo1_offerings_regular_weekly_treasury_bills.maturity_date IS 'The date of maturity for the Treasury Bills listed.';

COMMENT ON COLUMN treasury.pdo1_offerings_regular_weekly_treasury_bills.days_to_maturity IS 'Number of days remaining until maturity. All 13-week bills represent additional issues of bills with an original maturity of 26 weeks or 52 weeks. Certain 26-week bills represent additional issues of bills with an original maturity of 52 weeks. All 4-week and 8-week bills represent additional issues of bills with an original maturity of 17 weeks.';

COMMENT ON COLUMN treasury.pdo1_offerings_regular_weekly_treasury_bills.bids_tendered_mil_amt IS 'Amount of bids tendered in millions of dollars.';

COMMENT ON COLUMN treasury.pdo1_offerings_regular_weekly_treasury_bills.bids_acc_total_mil_amt IS 'Total amount of bids accepted in millions of dollars. Includes amount awarded to the Federal Reserve System.';

COMMENT ON COLUMN treasury.pdo1_offerings_regular_weekly_treasury_bills.bids_acc_comp_basis_mil_amt IS 'Amount of bids accepted on competitive basis in millions of dollars.';

COMMENT ON COLUMN treasury.pdo1_offerings_regular_weekly_treasury_bills.bids_acc_noncomp_basis_mil_amt IS 'Amount of bids accepted on non-competitive basis in millions of dollars. Tenders for $10 million or less from any one bidder are accepted in full at the high price of accepted competitive bids. All Treasury Marketable auctions are conducted in a single-price format as of November 2, 1998.';

COMMENT ON COLUMN treasury.pdo1_offerings_regular_weekly_treasury_bills.high_price_per_hundred IS 'The high price per hundred on total competitive bids accepted.';

COMMENT ON COLUMN treasury.pdo1_offerings_regular_weekly_treasury_bills.high_discount_rate IS 'The high discount rate on total competitive bids accepted in percent form.';

COMMENT ON COLUMN treasury.pdo1_offerings_regular_weekly_treasury_bills.high_investment_rate IS 'The high investment rate on total competitive bids accepted in percent form. Equivalent coupon-issue yield.';

COMMENT ON COLUMN treasury.pdo1_offerings_regular_weekly_treasury_bills.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.pdo2_offerings_other_than_weekly_bills (
	record_date DATE,
	auction_date DATE,
	issue_date DATE,
	securities_desc TEXT,
	period_to_final_maturity TEXT,
	tendered_mil_amt NUMERIC,
	acc_mil_amt NUMERIC,
	acc_yield_discount_margin NUMERIC,
	eq_price_for_notes_bonds NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.pdo2_offerings_other_than_weekly_bills IS 'PDO-2 - Offerings of Marketable Securities Other than Regular Weekly Treasury Bills. Each row represents the auctions results of marketable securities with amounts tendered and accepted amounts, yields, discount margin, and equivalent price.';

COMMENT ON COLUMN treasury.pdo2_offerings_other_than_weekly_bills.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.pdo2_offerings_other_than_weekly_bills.auction_date IS 'The date of the marketable securities auction.';

COMMENT ON COLUMN treasury.pdo2_offerings_other_than_weekly_bills.issue_date IS 'The date the markatable securities were issued.';

COMMENT ON COLUMN treasury.pdo2_offerings_other_than_weekly_bills.securities_desc IS 'The description of the marketable securities. Currently, all issues are sold at auction. For bill issues, the rate shown is the high bank discount rate. For note and bond issues, the rate shown is the interest rate. For details of bill offerings, see table PDO-1. As of October 1, 1997, all Treasury issues of notes and bonds are eligible for STRIPS.';

COMMENT ON COLUMN treasury.pdo2_offerings_other_than_weekly_bills.period_to_final_maturity IS 'The period of time until final maturity. From date of additional issue in case of a reopening.';

COMMENT ON COLUMN treasury.pdo2_offerings_other_than_weekly_bills.tendered_mil_amt IS 'Amount tendered for the marketable securities on auction day.';

COMMENT ON COLUMN treasury.pdo2_offerings_other_than_weekly_bills.acc_mil_amt IS 'Amount accepted for the marketable securities on auction day. In reopenings, the amount accepted is in addition to the amount of original offerings. Includes securities issued to the Federal Reserve System and to foreign and international monetary authorities, whether in exchange for maturing securities or for new cash.';

COMMENT ON COLUMN treasury.pdo2_offerings_other_than_weekly_bills.acc_yield_discount_margin IS 'The yield or discount margin for accepted amounts.';

COMMENT ON COLUMN treasury.pdo2_offerings_other_than_weekly_bills.eq_price_for_notes_bonds IS 'The equivalent price for notes and bonds for accepted amounts.';

COMMENT ON COLUMN treasury.pdo2_offerings_other_than_weekly_bills.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.public_debt_transactions (
	record_date DATE,
	transaction_type TEXT,
	security_market TEXT,
	security_type TEXT,
	security_type_desc TEXT,
	transaction_today_amt NUMERIC,
	transaction_mtd_amt NUMERIC,
	transaction_fytd_amt NUMERIC,
	table_nbr TEXT,
	table_nm TEXT,
	src_line_nbr BIGINT
);

CREATE INDEX IF NOT EXISTS public_debt_transactions_record_date_idx ON treasury.public_debt_transactions (record_date);

COMMENT ON TABLE treasury.public_debt_transactions IS 'Public Debt Transactions. Each row represents the amount of public debt issues and/or redemptions for the record_date, month-to-date, and year-to-date.';

COMMENT ON COLUMN treasury.public_debt_transactions.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.public_debt_transactions.transaction_type IS 'Indicates whether the transaction amount represents public debt issues or redemptions';

COMMENT ON COLUMN treasury.public_debt_transactions.security_market IS 'Indicates whether a security type is marketable or nonmarketable. Marketable Debt includes Treasury Bills, Notes, Bonds, Floating Rate Notes, and Inflation-Protected Securities where ownership can be transferred from one person or entity to another. They can also be traded on the secondary market. Nonmarketable securities include Savings Bonds, Government Account Series, State and Local Government Series, Domestic Series and Foreign Series securities where legal ownership cannot be transferred.';

COMMENT ON COLUMN treasury.public_debt_transactions.security_type IS 'The type of debt instrument issued to raise money needed to operate the federal government and pay off maturing obligations. Tier one of a two-tier hierarchy for capturing public debt transactions for various security types. Bills are Treasury securities that are sold at a discount from the par amount in terms ranging from days (cash management bills) to 4, 8, 13, 26, and 52 weeks. Bonds are Treasury securities that earn a fixed rate of interest every six months and are sold in terms of 20 and 30 years. Domestic Series are nonmarketable interest and noninterest-bearing securities issued periodically by the Treasury to the Resolution Funding Corporation (RFC) for investment of funds authorized under section 21B of the Federal Home Loan Bank Act. Federal Financing Bank is a government corporation and instrumentality of the United States, established in 1973 under the supervision of the Treasury with the primary mission to centralize and reduce the borrowing costs of federal and federally-assisted agencies, ensuring that government debt does not disrupt private financial markets. Foreign Series are zero coupon bonds that were established to allow foreign countries to sell debt at a reasonable rate while allowing the US government to guarantee their principal. Government Account Series are non-marketable, non-transferable Treasury securities issued directly to federal government trust funds and agencies. Hope Bonds represent the HOPE for Homeowners (H4H) Program which was created by Congress to help those at risk of default and foreclosure to refinance into more affordable, sustainable loans. Treasury Inflation-Protected Securities have a principal value that increases with inflation and decreases with deflation (as measured by the Consumer Price Index), while offering semiannual interest payments based on this adjusted principal. Notes are Treasury securities that earn a fixed rate of interest every six months and are sold in terms of 2, 3, 5, 7 and 10 years. State and Local Series represents Treasury securities offered for sale to issuers of state and local government tax-exempt debt to assist with compliance of yield restriction or arbitrage rebate provisions of the Internal Revenue Code. United States Savings Securities are issued directly to buyers (rather than auctioned) and are not traded in secondary markets.';

COMMENT ON COLUMN treasury.public_debt_transactions.security_type_desc IS 'Tier two of a two-tier hierarchy for capturing public debt transactions for various security types. This field only contains non-null values for records with a security type of Bills and United States Savings Securities. For records with null values the security type value can be used as a substitute. Cash Issue Price is the par value of Savings Bonds. Cash Management Series represents a Treasury bill not offered according to a schedule, but offered as the government''s borrowing needs warrant. Terms vary widely, from a few days to hundreds of days. Interest Increment represents the savings bonds interest. Regular Series Bills are government securities issued in terms from 4 weeks to 52 weeks. This does not include Cash Management Bills.';

COMMENT ON COLUMN treasury.public_debt_transactions.transaction_today_amt IS 'The total value of public debt issues or redemptions for the day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.public_debt_transactions.transaction_mtd_amt IS 'The month to date value of public debt issues or redemptions for the month. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.public_debt_transactions.transaction_fytd_amt IS 'The fiscal year to date value of public debt issues or redemptions for the fiscal year. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.public_debt_transactions.table_nbr IS 'The corresponding table number in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.public_debt_transactions.table_nm IS 'The name of the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.public_debt_transactions.src_line_nbr IS 'Indicates the row of the corresponding table on the Daily Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Daily Treasury Statement and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.qualified_tax (
	record_date DATE,
	interest_rate_pct NUMERIC,
	maturity_desc TEXT,
	psfy_pct NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.qualified_tax IS 'Historical Qualified Tax Credit Bond Interest Rates. Each row represents the historical interest rate, term to maturity, and permitted sinking fund yield for the reporting day.';

COMMENT ON COLUMN treasury.qualified_tax.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.qualified_tax.interest_rate_pct IS 'Historical QTCB interest rate';

COMMENT ON COLUMN treasury.qualified_tax.maturity_desc IS 'Term to maturity';

COMMENT ON COLUMN treasury.qualified_tax.psfy_pct IS 'Permitted Sinking Fund Yield: The maximum permitted yield for the sinking fund expected to be used to repay the issue under section 54A(d)(4)(C) of the IRC. The permitted sinking fund yield is equal to 110% of the long-term adjusted applicable federal rate (AFR), compounded semiannually. The permitted sinking fund yield is updated monthly.';

COMMENT ON COLUMN treasury.qualified_tax.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.rates_of_exchange (
	record_date DATE,
	country TEXT,
	currency TEXT,
	country_currency_desc TEXT,
	exchange_rate NUMERIC,
	effective_date DATE,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.rates_of_exchange IS 'Treasury Reporting Rates of Exchange. Each row represents a country, currency and exchange rate to the U.S. dollar.';

COMMENT ON COLUMN treasury.rates_of_exchange.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.rates_of_exchange.country IS 'Country associated with a given exchange rate.';

COMMENT ON COLUMN treasury.rates_of_exchange.currency IS 'Currency associated with a given exchange rate.';

COMMENT ON COLUMN treasury.rates_of_exchange.country_currency_desc IS 'Country and currency associated with a given exchange rate.';

COMMENT ON COLUMN treasury.rates_of_exchange.exchange_rate IS 'Exchange rate at which any foreign currency unit will be valued, and reported at, against the U.S. Dollar.';

COMMENT ON COLUMN treasury.rates_of_exchange.effective_date IS 'The date that a given exchange rate took effect.';

COMMENT ON COLUMN treasury.rates_of_exchange.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.rates_of_exchange_source (
	record_date DATE,
	country TEXT,
	currency TEXT,
	country_currency_desc TEXT,
	exchange_rate NUMERIC,
	effective_date DATE,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.rates_of_exchange_source IS 'Treasury Reporting Rates of Exchange Source. Each row represents a country, currency and exchange rate to the U.S. dollar.';

COMMENT ON COLUMN treasury.rates_of_exchange_source.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.rates_of_exchange_source.country IS 'Country associated with a given exchange rate.';

COMMENT ON COLUMN treasury.rates_of_exchange_source.currency IS 'Currency associated with a given exchange rate.';

COMMENT ON COLUMN treasury.rates_of_exchange_source.country_currency_desc IS 'Country and currency associated with a given exchange rate.';

COMMENT ON COLUMN treasury.rates_of_exchange_source.exchange_rate IS 'Exchange rate at which any foreign currency unit will be valued, and reported at, against the U.S. Dollar.';

COMMENT ON COLUMN treasury.rates_of_exchange_source.effective_date IS 'The date that a given exchange rate took effect.';

COMMENT ON COLUMN treasury.rates_of_exchange_source.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.rcm (
	record_date DATE,
	electronic_category_desc TEXT,
	channel_type_desc TEXT,
	tax_category_desc TEXT,
	net_collections_amt NUMERIC,
	electronic_category_id NUMERIC,
	channel_type_id NUMERIC,
	tax_category_id NUMERIC,
	src_line_nbr BIGINT
);

CREATE INDEX IF NOT EXISTS rcm_record_date_idx ON treasury.rcm (record_date);

COMMENT ON TABLE treasury.rcm IS 'U.S. Government Revenue Collections. Each row represents the net collections amount for the associated electronic category, channel type, and tax category on the given date.';

COMMENT ON COLUMN treasury.rcm.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.rcm.electronic_category_desc IS 'There are four electronic categories, which are mutually exclusive. The four categories are: 1. Fully Electronic - All - The government (Agency and Fiscal Service) processes these transactions electronically (Example: EFTPS transactions). 2. Fully Electronic - FS - Fiscal Service programs process these transactions electronically, but an agency processes some aspect of these transactions non-electronically (Example: OTC net electronic check transactions). 3. Electronic Settlement - Fiscal Service programs settle these transactions electronically, but also process some aspect of these transactions non-electronically (Example: Lockboxes and ECP). 4. Non-Electronic - The government processes these transactions non-electronically (Example: OTC net cash deposits).';

COMMENT ON COLUMN treasury.rcm.channel_type_desc IS 'Channel Program is the collections program reporting the data to Collections Information Repository (CIR). In most cases, the collection program name is synonymous with the concatenation of the Reporting Program and the Source Processing Program within CIR. However, Fiscal Service has provided derivation rules to enable specific breakdowns. The report lists the Channel Programs alphabetically within each collections channel. The four types are: 1. Over-the-Counter (OTC) - The OTC channel exists for collection information presented by the public or an agency to an agent or depositary in person or via an electronic terminal. 2. Mail - The mail channel exists for collection information presented by the public to an agent or depositary by mail. 3. Internet - The internet channel exists for collection information presented by the public or an agency to an agent or depositary over the Internet. It includes online banking transactions initiated by the public through private third party applications and received by an agent or depositary through a defined interface. 4. Bank - The bank channel exists for collection transactions presented by a member of the public to an agent or depositary through closed banking networks. It includes Automated Clearing House credit and Fedwire collection transactions.';

COMMENT ON COLUMN treasury.rcm.tax_category_desc IS 'There are five tax categories, which are not mutually exclusive. The Tax Category Total contains the sum of the Non-Tax and Internal Revenue Service (IRS) Tax amounts. The five categories are: 1. Non-Tax - Sum of IRS-Non-Tax and Non-Tax (other than IRS Non-Tax). 2. IRS Non-Tax - Collections for ALCs (Agency Location Codes) that begin with 2009 but do not include any of the IRS Service Centers. 3. IRS Tax - Collections for the IRS Service Center ALCs. 4. Non-Tax (other than IRS Non-Tax) - Collections that do not begin with ALC 2009. 5. IRS Tax & IRS Non-Tax - Sum of IRS Non-Tax and IRS Tax.';

COMMENT ON COLUMN treasury.rcm.net_collections_amt IS 'Dollar amount of transaction.';

COMMENT ON COLUMN treasury.rcm.electronic_category_id IS 'Identifier for the Electronic Category Description field.';

COMMENT ON COLUMN treasury.rcm.channel_type_id IS 'Identifier for the Channel Type Description field.';

COMMENT ON COLUMN treasury.rcm.tax_category_id IS 'Identifier for the Tax Category Description field.';

COMMENT ON COLUMN treasury.rcm.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.receipts_by_department (
	record_date DATE,
	receipt_line_item_nm TEXT,
	aid_cd TEXT,
	a_cd TEXT,
	main_cd TEXT,
	sub_cd TEXT,
	receipt_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.receipts_by_department IS 'Receipts by Department. Each row represents the receipt amount for each receipt line item, agency identifier, MAIN and SUB codes, and the A code, if applicable.';

COMMENT ON COLUMN treasury.receipts_by_department.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.receipts_by_department.receipt_line_item_nm IS 'The specific receipt line item associated with the classification of the receipt.';

COMMENT ON COLUMN treasury.receipts_by_department.aid_cd IS 'This field is the Agency Identifier. This is a three-digit code that is used in the Central Accounting and Reporting System (CARS) to identify the responsible federal agency.';

COMMENT ON COLUMN treasury.receipts_by_department.a_cd IS 'This field is populated if the Treasury Account Symbol (TAS) has no beginning or ending period of availability (POA). This will only be populated with the following values that are applicable to this report (X and F) and is only used by expenditure TAS.';

COMMENT ON COLUMN treasury.receipts_by_department.main_cd IS 'This is the four-digit code that identifies the type and purpose of the TAS. This code is based upon the United States Standard General Ledger (USSGL) and is assigned at the time the TAS is established in CARS.';

COMMENT ON COLUMN treasury.receipts_by_department.sub_cd IS 'This three-digit code is used to identify a TAS as an available receipt or to further define, at a more granular level (if necessary), a TAS.';

COMMENT ON COLUMN treasury.receipts_by_department.receipt_amt IS 'The amount of the receipt line item.';

COMMENT ON COLUMN treasury.receipts_by_department.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.reconciliations (
	record_date DATE,
	stmt_fiscal_year SMALLINT,
	restmt_flag TEXT,
	account_desc TEXT,
	component_desc TEXT,
	line_item_desc TEXT,
	position_bil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.reconciliations IS 'Reconciliations of Net Operating Cost and Budget Deficit. Each row represents the amount in billions for the associated Line Item Description in a given fiscal year.';

COMMENT ON COLUMN treasury.reconciliations.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.reconciliations.stmt_fiscal_year IS 'The fiscal year of the Statement. The federal government fiscal year runs from October 1 to September 30. For restatements, the year will be the previous fiscal year compared to the record_fiscal_year.';

COMMENT ON COLUMN treasury.reconciliations.restmt_flag IS 'Either a Y denoting that the line item is a restatement or a N denoting that the line item is the original.';

COMMENT ON COLUMN treasury.reconciliations.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.reconciliations.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.reconciliations.line_item_desc IS 'Description of operating, budget, or other line item.';

COMMENT ON COLUMN treasury.reconciliations.position_bil_amt IS 'Amount associated with Line Item Description.';

COMMENT ON COLUMN treasury.reconciliations.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.record_setting_auction (
	record_date DATE,
	security_type TEXT,
	security_term TEXT,
	first_auc_date_single_price DATE,
	low_rate_pct NUMERIC,
	first_auc_date_low_rate DATE,
	high_rate_pct NUMERIC,
	first_auc_date_high_rate DATE,
	high_offer_amt NUMERIC,
	first_auc_date_high_offer DATE,
	high_bid_cover_ratio NUMERIC,
	first_auc_date_high_bid_cover DATE,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.record_setting_auction IS 'Record-Setting Auction. Each row represents marketable Treasury securities auctioned since implementation of single-priced auctions for each security term listed.';

COMMENT ON COLUMN treasury.record_setting_auction.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.record_setting_auction.security_type IS 'U.S. Treasury marketable securities are debt instruments issued to raise money needed to operate the federal government and pay off maturing obligations. These liquid securities can be sold for cash in the secondary market.';

COMMENT ON COLUMN treasury.record_setting_auction.security_term IS 'The amount of time between the security''s issuance and maturity';

COMMENT ON COLUMN treasury.record_setting_auction.first_auc_date_single_price IS 'First auction using the single-price method for the security in the dataset.';

COMMENT ON COLUMN treasury.record_setting_auction.low_rate_pct IS 'The lowest rate (bills/CMBs), yield (notes/bonds/TIPS), discount margin (FRNs) for the security in the dataset.';

COMMENT ON COLUMN treasury.record_setting_auction.first_auc_date_low_rate IS 'The first auction for the security in the data set with the lowest rate (bills/CMBs), yield (notes/bonds/TIPS), or discount margin (FRNs).';

COMMENT ON COLUMN treasury.record_setting_auction.high_rate_pct IS 'The highest rate (bills/CMBs), yield (notes/bonds/TIPS), or discount margin (FRNs) for the security in the dataset.';

COMMENT ON COLUMN treasury.record_setting_auction.first_auc_date_high_rate IS 'The first auction for the security in the dataset with the highest rate (bills/CMBs), yield (notes/bonds/TIPS), or discount margin (FRNs).';

COMMENT ON COLUMN treasury.record_setting_auction.high_offer_amt IS 'The highest amount of securities being offered for purchase since the implementation of single-priced auctions for the security in the dataset.';

COMMENT ON COLUMN treasury.record_setting_auction.first_auc_date_high_offer IS 'The first auction for the security in the dataset with the highest offering amount.';

COMMENT ON COLUMN treasury.record_setting_auction.high_bid_cover_ratio IS 'The highest bid-to-cover ratio since the implementation of single-priced auctions for the security in the dataset.';

COMMENT ON COLUMN treasury.record_setting_auction.first_auc_date_high_bid_cover IS 'The first auction date for the security in the dataset with the highest bid-to-cover ratio.';

COMMENT ON COLUMN treasury.record_setting_auction.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.redemption_tables (
	redemp_period TEXT,
	issue_name TEXT,
	issue_year SMALLINT,
	issue_months TEXT,
	yield_from_issue_pct NUMERIC,
	redemp_value_10_amt NUMERIC,
	int_earned_10_amt NUMERIC,
	redemp_value_25_amt NUMERIC,
	int_earned_25_amt NUMERIC,
	redemp_value_50_amt NUMERIC,
	int_earned_50_amt NUMERIC,
	redemp_value_75_amt NUMERIC,
	int_earned_75_amt NUMERIC,
	redemp_value_100_amt NUMERIC,
	int_earned_100_amt NUMERIC,
	redemp_value_200_amt NUMERIC,
	int_earned_200_amt NUMERIC,
	redemp_value_500_amt NUMERIC,
	int_earned_500_amt NUMERIC,
	redemp_value_1000_amt NUMERIC,
	int_earned_1000_amt NUMERIC,
	redemp_value_5000_amt NUMERIC,
	int_earned_5000_amt NUMERIC,
	redemp_value_10000_amt NUMERIC,
	int_earned_10000_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.redemption_tables IS 'Redemption Tables. Each row lists the redemption value and interest earned of bonds by denomination and yield from issue for a specific redemption month/year.';

COMMENT ON COLUMN treasury.redemption_tables.redemp_period IS 'The month(s) for which redemption and interest earned values are applicable';

COMMENT ON COLUMN treasury.redemption_tables.issue_name IS 'Type of accrual savings bond (E, EE, and I)';

COMMENT ON COLUMN treasury.redemption_tables.issue_year IS 'Year an accrual savings bond was issued';

COMMENT ON COLUMN treasury.redemption_tables.issue_months IS 'Month(s) in which a given accrual savings bond was issued';

COMMENT ON COLUMN treasury.redemption_tables.yield_from_issue_pct IS 'Interest earnings expressed as a percentage on accrual savings bond from issue month/year to redemption date.';

COMMENT ON COLUMN treasury.redemption_tables.redemp_value_10_amt IS 'Total amount a $10 accrual savings bond is worth in that redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.int_earned_10_amt IS 'Interest earned on a $10 accrual savings bond from issue month/year to redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.redemp_value_25_amt IS 'Total amount a $25 accrual savings bond is worth in that redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.int_earned_25_amt IS 'Interest earned on a $25 accrual savings bond from issue month/year to redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.redemp_value_50_amt IS 'Total amount a $50 accrual savings bond is worth in that redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.int_earned_50_amt IS 'Interest earned on a $50 accrual savings bond from issue month/year to redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.redemp_value_75_amt IS 'Total amount a $75 accrual savings bond is worth in that redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.int_earned_75_amt IS 'Interest earned on a $75 accrual savings bond from issue month/year to redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.redemp_value_100_amt IS 'Total amount a $100 accrual savings bond is worth in that redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.int_earned_100_amt IS 'Interest earned on a $100 accrual savings bond from issue month/year to redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.redemp_value_200_amt IS 'Total amount a $200 accrual savings bond is worth in that redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.int_earned_200_amt IS 'Interest earned on a $200 accrual savings bond from issue month/year to redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.redemp_value_500_amt IS 'Total amount a $500 accrual savings bond is worth in that redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.int_earned_500_amt IS 'Interest earned on a $500 accrual savings bond from issue month/year to redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.redemp_value_1000_amt IS 'Total amount a $1,000 accrual savings bond is worth in that redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.int_earned_1000_amt IS 'Interest earned on a $1,000 accrual savings bond from issue month/year to redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.redemp_value_5000_amt IS 'Total amount a $5,000 accrual savings bond is worth in that redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.int_earned_5000_amt IS 'Interest earned on a $5,000 accrual savings bond from issue month/year to redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.redemp_value_10000_amt IS 'Total amount a $10,000 accrual savings bond is worth in that redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.int_earned_10000_amt IS 'Interest earned on a $10,000 accrual savings bond from issue month/year to redemption month/year';

COMMENT ON COLUMN treasury.redemption_tables.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.reforestation_trust_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.reforestation_trust_fund_expected IS 'Reforestation Trust Fund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.reforestation_trust_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.reforestation_trust_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.reforestation_trust_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.reforestation_trust_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.reforestation_trust_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.reforestation_trust_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.reforestation_trust_fund_expected.fiscal_year_expected_thous_amt IS 'Amount associated with Line Item Description Or Code. (in Thousands)';

COMMENT ON COLUMN treasury.reforestation_trust_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.reforestation_trust_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.reforestation_trust_fund_results IS 'Reforestation Trust Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.reforestation_trust_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.reforestation_trust_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.reforestation_trust_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.reforestation_trust_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.reforestation_trust_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.reforestation_trust_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.reforestation_trust_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.reforestation_trust_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.savings_bonds_mud (
	record_date DATE,
	series_cd TEXT,
	bonds_issued_cnt NUMERIC,
	bonds_out_cnt NUMERIC,
	txn_year_month TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.savings_bonds_mud IS 'Matured Unredeemed Debt. Each row includes the number of issued and unredeemed savings bonds by series and date that are still a debt obligation to the U.S. Treasury.';

COMMENT ON COLUMN treasury.savings_bonds_mud.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.savings_bonds_mud.series_cd IS 'Various savings bonds released at different times in history';

COMMENT ON COLUMN treasury.savings_bonds_mud.bonds_issued_cnt IS 'Bonds that have been officially offered for sale.';

COMMENT ON COLUMN treasury.savings_bonds_mud.bonds_out_cnt IS 'Bonds still in circulation that have not been redeemed.';

COMMENT ON COLUMN treasury.savings_bonds_mud.txn_year_month IS 'The month and year for which transactions were recorded.';

COMMENT ON COLUMN treasury.savings_bonds_mud.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.savings_bonds_pcs (
	record_date DATE,
	series_cd TEXT,
	type_cd TEXT,
	total_pcs_cnt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.savings_bonds_pcs IS 'Piece Information by Series. Each row includes the number of either issued or redeemed savings bonds by series and date.';

COMMENT ON COLUMN treasury.savings_bonds_pcs.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.savings_bonds_pcs.series_cd IS 'Various savings bonds released at different times in history.';

COMMENT ON COLUMN treasury.savings_bonds_pcs.type_cd IS 'Indicates whether the bonds are issued, redeemed or outstanding.';

COMMENT ON COLUMN treasury.savings_bonds_pcs.total_pcs_cnt IS 'The total count of savings bonds of a particular series and type.';

COMMENT ON COLUMN treasury.savings_bonds_pcs.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.savings_bonds_report (
	record_date DATE,
	series_cd TEXT,
	series_desc TEXT,
	bonds_issued_cnt NUMERIC,
	bonds_redeemed_cnt NUMERIC,
	bonds_out_cnt NUMERIC,
	bonds_matured_cnt NUMERIC,
	bonds_unmatured_cnt NUMERIC,
	matured_redeemed_cnt NUMERIC,
	matured_unredeemed_cnt NUMERIC,
	unmatured_redeemed_cnt NUMERIC,
	unmatured_unredeemed_cnt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.savings_bonds_report IS 'Paper Savings Bonds Issues, Redemptions, and Maturities by Series. Each row details the number of bonds in each series that are issued, redeemed, outstanding, matured, unmatured, matured and unredeemed, matured and redeemed, unmatured and unredeemed, and unmatured and redeemed.';

COMMENT ON COLUMN treasury.savings_bonds_report.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.savings_bonds_report.series_cd IS 'Savings bond series code for various savings bonds released at different times in history.';

COMMENT ON COLUMN treasury.savings_bonds_report.series_desc IS 'Savings bond series name for various savings bonds released at different times in history.';

COMMENT ON COLUMN treasury.savings_bonds_report.bonds_issued_cnt IS 'Count of bonds that have officially been offered for sale.';

COMMENT ON COLUMN treasury.savings_bonds_report.bonds_redeemed_cnt IS 'Count of bonds that have been bought back at the request of the customer.';

COMMENT ON COLUMN treasury.savings_bonds_report.bonds_out_cnt IS 'Count of bonds still in circulation that have not been redeemed.';

COMMENT ON COLUMN treasury.savings_bonds_report.bonds_matured_cnt IS 'Count of bonds purchased that are past their interest bearing maturity date.';

COMMENT ON COLUMN treasury.savings_bonds_report.bonds_unmatured_cnt IS 'Count of bonds purchased that are still accumulating interest.';

COMMENT ON COLUMN treasury.savings_bonds_report.matured_redeemed_cnt IS 'Count of bonds purchased that are past their interest bearing maturity date and have been bought back at the request of the customer.';

COMMENT ON COLUMN treasury.savings_bonds_report.matured_unredeemed_cnt IS 'Count of bonds purchased that are past their interest bearing maturity date and have not been requested to be bought back by bond holders.';

COMMENT ON COLUMN treasury.savings_bonds_report.unmatured_redeemed_cnt IS 'Count of bonds purchased that are not past their interest bearing maturity date and have been bought back at the request of the customer.';

COMMENT ON COLUMN treasury.savings_bonds_report.unmatured_unredeemed_cnt IS 'Count of bonds purchased that are neither past their interest bearing maturity date nor have been requested to be bought back by bond holders.';

COMMENT ON COLUMN treasury.savings_bonds_report.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.sb_value (
	redemp_period TEXT,
	redemption_year SMALLINT,
	redemption_month SMALLINT,
	series_cd TEXT,
	issue_year SMALLINT,
	issue_jan_amt NUMERIC,
	issue_feb_amt NUMERIC,
	issue_mar_amt NUMERIC,
	issue_apr_amt NUMERIC,
	issue_may_amt NUMERIC,
	issue_jun_amt NUMERIC,
	issue_jul_amt NUMERIC,
	issue_aug_amt NUMERIC,
	issue_sep_amt NUMERIC,
	issue_oct_amt NUMERIC,
	issue_nov_amt NUMERIC,
	issue_dec_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.sb_value IS 'Savings Bonds Value Files. Each row contains savings bonds redemption values for a $25 denomination of a specific redemption month and year. There are values for all issue months of a specific issue year and series.';

COMMENT ON COLUMN treasury.sb_value.redemp_period IS 'The month(s) for which redemption and interest earned values are applicable.';

COMMENT ON COLUMN treasury.sb_value.redemption_year IS 'The year for which redemption values are applicable.';

COMMENT ON COLUMN treasury.sb_value.redemption_month IS 'The month for which redemption values are applicable.';

COMMENT ON COLUMN treasury.sb_value.series_cd IS 'I = Series I (Denominations of $25), E = Series E (Denominations of $25), N = Series EE (Denominations of $25), S = Savings Notes (Denominations of $25)';

COMMENT ON COLUMN treasury.sb_value.issue_year IS '4 Digits representing year savings bond was issued.';

COMMENT ON COLUMN treasury.sb_value.issue_jan_amt IS 'Redemption value of bond purchased in January of issue year.';

COMMENT ON COLUMN treasury.sb_value.issue_feb_amt IS 'Redemption value of bond purchased in February of issue year.';

COMMENT ON COLUMN treasury.sb_value.issue_mar_amt IS 'Redemption value of bond purchased in March of issue year.';

COMMENT ON COLUMN treasury.sb_value.issue_apr_amt IS 'Redemption value of bond purchased in April of issue year.';

COMMENT ON COLUMN treasury.sb_value.issue_may_amt IS 'Redemption value of bond purchased in May of issue year.';

COMMENT ON COLUMN treasury.sb_value.issue_jun_amt IS 'Redemption value of bond purchased in June of issue year.';

COMMENT ON COLUMN treasury.sb_value.issue_jul_amt IS 'Redemption value of bond purchased in July of issue year.';

COMMENT ON COLUMN treasury.sb_value.issue_aug_amt IS 'Redemption value of bond purchased in August of issue year.';

COMMENT ON COLUMN treasury.sb_value.issue_sep_amt IS 'Redemption value of bond purchased in September of issue year.';

COMMENT ON COLUMN treasury.sb_value.issue_oct_amt IS 'Redemption value of bond purchased in October of issue year.';

COMMENT ON COLUMN treasury.sb_value.issue_nov_amt IS 'Redemption value of bond purchased in November of issue year.';

COMMENT ON COLUMN treasury.sb_value.issue_dec_amt IS 'Redemption value of bond purchased in December of issue year.';

COMMENT ON COLUMN treasury.sb_value.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.schedules_fed_debt (
	record_date DATE,
	debt_holder_type TEXT,
	security_class1_desc TEXT,
	security_class2_desc TEXT,
	principal_mil_amt NUMERIC,
	accrued_int_payable_mil_amt NUMERIC,
	net_unamortized_mil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.schedules_fed_debt IS 'Schedules of Federal Debt by Month. Each row represents the amount of principal, accrued interest payable, and net unamortized debt organized by security class and month.';

COMMENT ON COLUMN treasury.schedules_fed_debt.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.schedules_fed_debt.debt_holder_type IS 'Indicates whether the debt is held by the public or part of intragovernmental holdings.';

COMMENT ON COLUMN treasury.schedules_fed_debt.security_class1_desc IS 'Tier one of a two-tier hierarchy for categorizing federal debt.';

COMMENT ON COLUMN treasury.schedules_fed_debt.security_class2_desc IS 'Tier two of a two-tier hierarchy for categorizing federal debt.';

COMMENT ON COLUMN treasury.schedules_fed_debt.principal_mil_amt IS 'Principal amount is the face value of federal debt. It is the amount borrowed or the amount still owed without interest. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.schedules_fed_debt.accrued_int_payable_mil_amt IS 'Interest owed by the federal government that has not been paid. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.schedules_fed_debt.net_unamortized_mil_amt IS 'The amount of total premiums outstanding less the amount that has already been amortized. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.schedules_fed_debt.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.schedules_fed_debt_daily_activity (
	record_date DATE,
	type TEXT,
	public_prin_borrowings_amt NUMERIC,
	public_prin_repayments_amt NUMERIC,
	public_interest_accrued_amt NUMERIC,
	public_interest_paid_amt NUMERIC,
	public_net_unamortized_amt NUMERIC,
	public_net_amortization_amt NUMERIC,
	intragov_prin_net_increase_amt NUMERIC,
	intragov_interest_accrued_amt NUMERIC,
	intragov_interest_paid_amt NUMERIC,
	intragov_net_unamortized_amt NUMERIC,
	intragov_net_amortization_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.schedules_fed_debt_daily_activity IS 'Daily Activity . Each row represents the daily amount of public principal borrowings, public principal repayments, public interest accrued, public interest paid, public net unamortized, public net amortization, intragov principal net increase, intragov interest accrued, intragov interest paid, intragov net unamortized, & intragov net amortization. For each fiscal year there is included a row to indicate the End of Fiscal Year Balance as of 9-30-YYYY. For each fiscal year there is included a row to indicate the running total.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.type IS 'Indicates whether the row is a daily amount, total, or end of fiscal year balance.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.public_prin_borrowings_amt IS 'Amount of public principal borrowings for specified day.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.public_prin_repayments_amt IS 'Amount of public principal repayments for specified day.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.public_interest_accrued_amt IS 'Amount of public interest accrued for specified day.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.public_interest_paid_amt IS 'Amount of public interest paid for specified day.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.public_net_unamortized_amt IS 'Amount of public net unamortized for specified day.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.public_net_amortization_amt IS 'Amount of public net amortization for specified day.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.intragov_prin_net_increase_amt IS 'Amount of intragov principal net increase for specified day.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.intragov_interest_accrued_amt IS 'Amount of intragov interest accrued for specified day.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.intragov_interest_paid_amt IS 'Amount of intragov interest paid for specified day.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.intragov_net_unamortized_amt IS 'Amount of intragov net unamortized for specified day.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.intragov_net_amortization_amt IS 'Amount of intragov net amortization for specified day.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_activity.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.schedules_fed_debt_daily_summary (
	record_date DATE,
	public_principal_mil_amt NUMERIC,
	public_accr_int_pay_mil_amt NUMERIC,
	public_net_unamortized_mil_amt NUMERIC,
	intragov_principal_mil_amt NUMERIC,
	intragov_accr_int_pay_mil_amt NUMERIC,
	intragov_net_unamort_mil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.schedules_fed_debt_daily_summary IS 'Daily Summary. Each row represents the Debt Held by the Public and Intragovernmental Debt Holdings principal, accrued interest payable, and net unamortized daily balances.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_summary.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_summary.public_principal_mil_amt IS 'Amount of debt held by public principal balance for specified day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_summary.public_accr_int_pay_mil_amt IS 'Amount of debt held by public accrued interest payable balance for specified day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_summary.public_net_unamortized_mil_amt IS 'Amount of debt held by public net unamortized balance for specified day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_summary.intragov_principal_mil_amt IS 'Amount of intragovernmental debt holdings principal balance for specified day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_summary.intragov_accr_int_pay_mil_amt IS 'Amount of intragovernmental debt holdings accrued interest payable balance for specified day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_summary.intragov_net_unamort_mil_amt IS 'Amount of intragovernmental debt holdings net unamortized balance for specified day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.schedules_fed_debt_daily_summary.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.schedules_fed_debt_fytd (
	record_date DATE,
	debt_holder_type TEXT,
	security_class1_desc TEXT,
	security_class2_desc TEXT,
	principal_mil_amt NUMERIC,
	accrued_int_payable_mil_amt NUMERIC,
	net_unamortized_mil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.schedules_fed_debt_fytd IS 'Schedules of Federal Debt, Fiscal Year-to-Date. Each row represents the amount of principal, accrued interest payable, and net unamortized debt organized by security class and fiscal year.';

COMMENT ON COLUMN treasury.schedules_fed_debt_fytd.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.schedules_fed_debt_fytd.debt_holder_type IS 'Indicates whether the debt is held by the public or part of intragovernmental holdings.';

COMMENT ON COLUMN treasury.schedules_fed_debt_fytd.security_class1_desc IS 'Tier one of a two-tier hierarchy for categorizing federal debt.';

COMMENT ON COLUMN treasury.schedules_fed_debt_fytd.security_class2_desc IS 'Tier two of a two-tier hierarchy for categorizing federal debt.';

COMMENT ON COLUMN treasury.schedules_fed_debt_fytd.principal_mil_amt IS 'Principal amount is the face value of federal debt. It is the amount borrowed or the amount still owed without interest. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.schedules_fed_debt_fytd.accrued_int_payable_mil_amt IS 'Interest owed by the federal government that has not been paid. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.schedules_fed_debt_fytd.net_unamortized_mil_amt IS 'The amount of total premiums outstanding less the amount that has already been amortized. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.schedules_fed_debt_fytd.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.securities_accounts (
	record_date DATE,
	unrestrict_primary_accts_cnt NUMERIC,
	funded_accts_cnt NUMERIC,
	trans_month TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.securities_accounts IS 'Accounts. Count of unrestricted primary accounts and funded accounts in TreasuryDirect for a given month.';

COMMENT ON COLUMN treasury.securities_accounts.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.securities_accounts.unrestrict_primary_accts_cnt IS 'Number of unrestricted primary accounts. An unrestricted primary account is a personal account opened in TreasuryDirect. Once a Primary account is opened, a user may establish Minor or Custom Linked accounts that are accessed only from their Primary account. Minor linked accounts are not available in entity accounts.';

COMMENT ON COLUMN treasury.securities_accounts.funded_accts_cnt IS 'The number of funded accounts. Funded accounts are Treasury Direct accounts containing holdings.';

COMMENT ON COLUMN treasury.securities_accounts.trans_month IS 'The period during which count of accounts is represented.';

COMMENT ON COLUMN treasury.securities_accounts.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.securities_c_of_i (
	record_date DATE,
	outstanding_cert_indebt_amt NUMERIC,
	trans_month TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.securities_c_of_i IS 'Certificates of Indebtedness. Dollar amount of outstanding certificates of indebtedness issued in TreasuryDirect at month end.';

COMMENT ON COLUMN treasury.securities_c_of_i.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.securities_c_of_i.outstanding_cert_indebt_amt IS 'C of I hold by issuers of state and local government tax-exempt debt to assist with compliance of yield restriction or arbitrage rebate provisions of the Internal Revenue Code. The Zero-Percent Certificate of Indebtedness (Zero-Percent C of I or simply, C of I) is a Treasury security that does not earn any interest. It is intended to be used as a source of funds for traditional Treasury security purchases.';

COMMENT ON COLUMN treasury.securities_c_of_i.trans_month IS 'The month end for which an outstanding certificates of indebtedness amount is represented.';

COMMENT ON COLUMN treasury.securities_c_of_i.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.securities_conversions (
	record_date DATE,
	security_class_desc TEXT,
	paper_sb_conversions_cnt NUMERIC,
	paper_sb_conversions_amt NUMERIC,
	trans_month TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.securities_conversions IS 'Conversions of Paper Savings Bonds. Dollar value and count of paper savings bonds converted to electronic savings bonds in TreasuryDirect for a given savings bond series and month.';

COMMENT ON COLUMN treasury.securities_conversions.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.securities_conversions.security_class_desc IS 'Indicates whether a savings bond is series E, EE, or I.';

COMMENT ON COLUMN treasury.securities_conversions.paper_sb_conversions_cnt IS 'Count of paper savings bonds converted to electronic savings bonds on TreasuryDirect.';

COMMENT ON COLUMN treasury.securities_conversions.paper_sb_conversions_amt IS 'Dollar value of paper savings bonds converted to electronic savings bonds on TreasuryDirect.';

COMMENT ON COLUMN treasury.securities_conversions.trans_month IS 'The period during which transfers of marketable securities occurred.';

COMMENT ON COLUMN treasury.securities_conversions.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.securities_outstanding (
	record_date DATE,
	security_type_desc TEXT,
	security_class_desc TEXT,
	securities_outstanding_amt NUMERIC,
	trans_month TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.securities_outstanding IS 'Outstanding. Dollar value of securities outstanding for a particular security type and class in TreasuryDirect at month end.';

COMMENT ON COLUMN treasury.securities_outstanding.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.securities_outstanding.security_type_desc IS 'Tier one of a two-tier hierarchy for categorizing Treasury securities. Indicates whether a security is marketable or a savings bond.';

COMMENT ON COLUMN treasury.securities_outstanding.security_class_desc IS 'Tier two of a two-tier hierarchy for categorizing Treasury securities. Indicates whether a marketable security is a bill, note, bond or Treasury Inflation-Protected Securities (TIPS), or whether a savings bond is series E, EE, or I.';

COMMENT ON COLUMN treasury.securities_outstanding.securities_outstanding_amt IS 'Dollar value of securities outstanding in TreasuryDirect for a given month.';

COMMENT ON COLUMN treasury.securities_outstanding.trans_month IS 'The period during which outstanding securities are applicable.';

COMMENT ON COLUMN treasury.securities_outstanding.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.securities_redemptions (
	record_date DATE,
	security_type_desc TEXT,
	security_class_desc TEXT,
	securities_redeemed_cnt NUMERIC,
	securities_redeemed_amt NUMERIC,
	trans_month TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.securities_redemptions IS 'Redemptions. Dollar value and count of securities redeemed for a particular security type and class for a given month.';

COMMENT ON COLUMN treasury.securities_redemptions.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.securities_redemptions.security_type_desc IS 'Tier one of a two-tier hierarchy for categorizing Treasury securities. Indicates whether a security is marketable or a savings bond.';

COMMENT ON COLUMN treasury.securities_redemptions.security_class_desc IS 'Tier two of a two-tier hierarchy for categorizing Treasury securities. Indicates whether a marketable security is a bill, note, bond or Treasury Inflation-Protected Securities (TIPS), or whether a savings bond is series E, EE, or I.';

COMMENT ON COLUMN treasury.securities_redemptions.securities_redeemed_cnt IS 'The number of securities redeemed in TreasuryDirect for a given month.';

COMMENT ON COLUMN treasury.securities_redemptions.securities_redeemed_amt IS 'Dollar value of securities redeemed in TreasuryDirect for a given month.';

COMMENT ON COLUMN treasury.securities_redemptions.trans_month IS 'The period during which redemptions occurred.';

COMMENT ON COLUMN treasury.securities_redemptions.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.securities_sales (
	record_date DATE,
	security_type_desc TEXT,
	security_class_desc TEXT,
	securities_sold_cnt NUMERIC,
	gross_sales_amt NUMERIC,
	returned_sales_amt NUMERIC,
	net_sales_amt NUMERIC,
	trans_month TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.securities_sales IS 'Sales. Gross sales, returns, net sales, and count of securities for a particular security type and class for a given month.';

COMMENT ON COLUMN treasury.securities_sales.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.securities_sales.security_type_desc IS 'Tier one of a two-tier hierarchy for categorizing Treasury securities. Indicates whether a security is marketable or a savings bond.';

COMMENT ON COLUMN treasury.securities_sales.security_class_desc IS 'Tier two of a two-tier hierarchy for categorizing Treasury securities. Indicates whether a marketable security is a bill, note, bond or Treasury Inflation-Protected Securities (TIPS), or whether a savings bond is series E, EE, or I.';

COMMENT ON COLUMN treasury.securities_sales.securities_sold_cnt IS 'The number of securities sold in TreasuryDirect for a given month.';

COMMENT ON COLUMN treasury.securities_sales.gross_sales_amt IS 'Gross dollar value of securities sold in TreasuryDirect for a given month.';

COMMENT ON COLUMN treasury.securities_sales.returned_sales_amt IS 'Dollar value of returned securities in TreasuryDirect for a given month.';

COMMENT ON COLUMN treasury.securities_sales.net_sales_amt IS 'Net dollar value of securities sold in TreasuryDirect for a given month. Net sales is calculated as gross sales minus returned sales.';

COMMENT ON COLUMN treasury.securities_sales.trans_month IS 'The period during which sales occurred.';

COMMENT ON COLUMN treasury.securities_sales.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.securities_sales_term (
	record_date DATE,
	security_type_desc TEXT,
	security_class_desc TEXT,
	security_term_nbr NUMERIC,
	securities_sold_cnt NUMERIC,
	securities_sold_amt NUMERIC,
	from_cert_of_indebt_ind TEXT,
	trans_month TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.securities_sales_term IS 'Sales by Term. Dollar value count of securities sold for a particular security type and class for a given month.';

COMMENT ON COLUMN treasury.securities_sales_term.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.securities_sales_term.security_type_desc IS 'Tier one of a two-tier hierarchy for categorizing Treasury securities. Indicates whether a security is marketable or a savings bond.';

COMMENT ON COLUMN treasury.securities_sales_term.security_class_desc IS 'Tier two of a two-tier hierarchy for categorizing Treasury securities. Indicates whether a marketable security is a bill, note, bond or Treasury Inflation-Protected Securities (TIPS), or whether a savings bond is series EE or I.';

COMMENT ON COLUMN treasury.securities_sales_term.security_term_nbr IS 'The duration of a particular marketable security type. The term for Bills is expressed in weeks and all other marketable security types are expressed in years. Savings bonds do not have a given duration and are assigned a 0 for their security_term_nbr.';

COMMENT ON COLUMN treasury.securities_sales_term.securities_sold_cnt IS 'The number of securities sold in TreasuryDirect for a given month.';

COMMENT ON COLUMN treasury.securities_sales_term.securities_sold_amt IS 'The dollar value of securities sold in TreasuryDirect for a given month.';

COMMENT ON COLUMN treasury.securities_sales_term.from_cert_of_indebt_ind IS 'Indicates whether or not the securities sold were from certificates of indebtedness.';

COMMENT ON COLUMN treasury.securities_sales_term.trans_month IS 'The period during which sales occurred.';

COMMENT ON COLUMN treasury.securities_sales_term.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.securities_transfers (
	record_date DATE,
	from_legacy_system_cnt NUMERIC,
	from_legacy_system_amt NUMERIC,
	from_commercial_book_entry_cnt NUMERIC,
	from_commercial_book_entry_amt NUMERIC,
	total_incoming_transfers_cnt NUMERIC,
	total_incoming_transfers_amt NUMERIC,
	trans_month TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.securities_transfers IS 'Transfers of Marketable Securities. Dollar value and count of marketable securities transferred to TreasuryDirect for a given month.';

COMMENT ON COLUMN treasury.securities_transfers.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.securities_transfers.from_legacy_system_cnt IS 'Count of marketable securities transferred from legacy Treasury Direct and legacy holding system. Legacy Treasury Direct is the system used prior to TreasuryDirect for purchases, reinvestments, new accounts, and incoming transfers of individual accounts. The legacy holding system is the location to maintain securities currently held in legacy Treasury Direct until they mature.';

COMMENT ON COLUMN treasury.securities_transfers.from_legacy_system_amt IS 'Dollar value of marketable securities transferred from legacy Treasury Direct and legacy holding system.';

COMMENT ON COLUMN treasury.securities_transfers.from_commercial_book_entry_cnt IS 'Count of marketable securities transferred from commercial book entry. The commercial book entry system is a tiered system in which an investor''s ownership of securities is reflected only on the records of the institution (e.g., broker-dealer) where the investor maintains his or her securities account. The institution maintains its account at a depository institution or a Federal Reserve Bank.';

COMMENT ON COLUMN treasury.securities_transfers.from_commercial_book_entry_amt IS 'Dollar value of marketable securities transferred from commercial book entry.';

COMMENT ON COLUMN treasury.securities_transfers.total_incoming_transfers_cnt IS 'Total count of incoming transfers to TreasuryDirect from legacy Treasury Direct, legacy holding system, and commercial book entry.';

COMMENT ON COLUMN treasury.securities_transfers.total_incoming_transfers_amt IS 'Total dollar value of incoming transfers to TreasuryDirect from legacy Treasury Direct, legacy holding system, and commercial book entry.';

COMMENT ON COLUMN treasury.securities_transfers.trans_month IS 'The period during which transfers of marketable securities occurred.';

COMMENT ON COLUMN treasury.securities_transfers.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.short_term_cash_investments (
	record_date DATE,
	transaction_type TEXT,
	transaction_type_desc TEXT,
	depositary_type_a_amt NUMERIC,
	depositary_type_b_amt NUMERIC,
	depositary_type_c_amt NUMERIC,
	total_amt NUMERIC,
	table_nbr TEXT,
	table_nm TEXT,
	sub_table_name TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.short_term_cash_investments IS 'Short-Term Cash Investments. Each row represents the deposits and/or withdrawals of short-term cash investments for record_date broken down by type of depository.';

COMMENT ON COLUMN treasury.short_term_cash_investments.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.short_term_cash_investments.transaction_type IS 'Tier one of a two-tier hierarchy for categorizing short-term cash investments. Indicates whether the transaction amount represents deposits or withdrawals.';

COMMENT ON COLUMN treasury.short_term_cash_investments.transaction_type_desc IS 'Tier two of a two-tier hierarchy for categorizing short-term cash investments. This field only contains null values for records with a transaction type value of Opening Balance Today and Closing Balance Today. Withdrawals - Depositary Initiated (relevant to the Treasury Tax & Loan Program (TT&L)) refers to the TT&L Depositary voluntary withdrawal of Treasury deposits from the TT&L depositary''s main note balance account and remitted to the Treasury''s General Account. Repo Investment represents an agreement whereby the transferor, a repo party, transfers a security to a transferee, a repo counterparty, in exchange for cash and concurrently agrees to reacquire that security at a future date for an amount equal to the cash exchanged plus a stipulated interest factor. In most cases, the securities do not change hands and the buyer does not have the right to sell them. Repurchase agreements are treated as collateralized loans instead of transactions in the instrument. Special Direct Investment (relevant to the TT&L program) refers to the placement of Treasury funds with a designated TT&L depositary and a corresponding increase in a depositary''s main note balance, where the investment specifically is identified as special direct Investment, and the investment may be secured by collateral retained in the possession of the depositary pursuant to the terms of 203.24(c)(2)(i). Term Investment (relevant to the TT&L program) refers to the investment of excess operating funds with participating financial institutions with a predetermined rate resulting from a bidding process for a predetermined period of time. Transfers from Depositaries (relevant to the TT&L program) refers to total withdrawals of Treasury deposits from TT&L depositary main note balance accounts, Term investments, and Repo investments. The funds are deposited into the Treasury''s General Account. Withdrawals - Treasury Initiated (relevant to the TT&L program) refers to the Treasury initiated withdrawal of Treasury deposits from the TT&L.';

COMMENT ON COLUMN treasury.short_term_cash_investments.depositary_type_a_amt IS 'The amount of deposits or withdrawals for depositary type A. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.short_term_cash_investments.depositary_type_b_amt IS 'The amount of deposits or withdrawals for depositary type B. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.short_term_cash_investments.depositary_type_c_amt IS 'The amount of deposits or withdrawals for depositary type C. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.short_term_cash_investments.total_amt IS 'Total amount of transactions across all depositary types for the day. All figures are rounded to the nearest million.';

COMMENT ON COLUMN treasury.short_term_cash_investments.table_nbr IS 'The corresponding table number in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.short_term_cash_investments.table_nm IS 'The name of the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.short_term_cash_investments.sub_table_name IS 'Additional detail about the corresponding table in the Daily Treasury Statement.';

COMMENT ON COLUMN treasury.short_term_cash_investments.src_line_nbr IS 'Indicates the row of the corresponding table on the Daily Treasury Statement where a data point can be found. This can assist in structuring the data in a similar format to the Daily Treasury Statement and in understanding potential hierarchies within the table.';

CREATE TABLE IF NOT EXISTS treasury.slgs_demand_deposit_rates (
	record_date DATE,
	annualized_effective_rate NUMERIC,
	daily_factor NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.slgs_demand_deposit_rates IS 'Demand Deposit Rate. Each row represents the annualized effective rate and daily factor for each day.';

COMMENT ON COLUMN treasury.slgs_demand_deposit_rates.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.slgs_demand_deposit_rates.annualized_effective_rate IS 'The annual interest rate for demand deposit securities.';

COMMENT ON COLUMN treasury.slgs_demand_deposit_rates.daily_factor IS 'The daily interest rate for demand deposit securities.';

COMMENT ON COLUMN treasury.slgs_demand_deposit_rates.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.slgs_savings_bonds (
	record_date DATE,
	series_cd TEXT,
	issued_pieces_cnt NUMERIC,
	issued_pieces_amt NUMERIC,
	redeemed_pieces_cnt NUMERIC,
	redeemed_pieces_amt NUMERIC,
	outstanding_pieces_cnt NUMERIC,
	outstanding_pieces_amt NUMERIC,
	interest_amt NUMERIC,
	average_maturity_nbr NUMERIC,
	txn_year_month TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.slgs_savings_bonds IS 'Savings Bonds Securities. Each row represents the value and number of issued, redeemed, and outstanding bonds by series as well as the interest fee amount and average maturity.';

COMMENT ON COLUMN treasury.slgs_savings_bonds.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.slgs_savings_bonds.series_cd IS 'Types of savings bonds released at different times in history.';

COMMENT ON COLUMN treasury.slgs_savings_bonds.issued_pieces_cnt IS 'Number of bonds sold for the month.';

COMMENT ON COLUMN treasury.slgs_savings_bonds.issued_pieces_amt IS 'Dollar value for the bonds sold for the month .';

COMMENT ON COLUMN treasury.slgs_savings_bonds.redeemed_pieces_cnt IS 'Number of bonds paid off at the request of the customer.';

COMMENT ON COLUMN treasury.slgs_savings_bonds.redeemed_pieces_amt IS 'Amount paid to the customer for the redemption of bonds.';

COMMENT ON COLUMN treasury.slgs_savings_bonds.outstanding_pieces_cnt IS 'Number of bonds that have not been redeemed by the customer.';

COMMENT ON COLUMN treasury.slgs_savings_bonds.outstanding_pieces_amt IS 'Debt amount still owed for bonds that have not been redeemed.';

COMMENT ON COLUMN treasury.slgs_savings_bonds.interest_amt IS 'Amount of interest paid when customer requests redemption.';

COMMENT ON COLUMN treasury.slgs_savings_bonds.average_maturity_nbr IS 'Number of years and months required to meet face value of bond.';

COMMENT ON COLUMN treasury.slgs_savings_bonds.txn_year_month IS 'The month and year for which transactions were recorded.';

COMMENT ON COLUMN treasury.slgs_savings_bonds.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.slgs_securities (
	record_date DATE,
	new_subscriptions_cnt NUMERIC,
	new_subscriptions_amt NUMERIC,
	cancelled_subscriptions_cnt NUMERIC,
	cancelled_subscriptions_amt NUMERIC,
	issues_0_3_mos_cnt NUMERIC,
	issues_0_3_mos_amt NUMERIC,
	issues_3_6_mos_cnt NUMERIC,
	issues_3_6_mos_amt NUMERIC,
	issues_6_mos_to_2_yrs_cnt NUMERIC,
	issues_6_mos_to_2_yrs_amt NUMERIC,
	issues_2_5_yrs_cnt NUMERIC,
	issues_2_5_yrs_amt NUMERIC,
	issues_5_10_yrs_cnt NUMERIC,
	issues_5_10_yrs_amt NUMERIC,
	issues_over_10_yrs_cnt NUMERIC,
	issues_over_10_yrs_amt NUMERIC,
	outstanding_0_3_mos_cnt NUMERIC,
	outstanding_0_3_mos_amt NUMERIC,
	outstanding_3_6_mos_cnt NUMERIC,
	outstanding_3_6_mos_amt NUMERIC,
	outstanding_6_mos_to_2_yrs_cnt NUMERIC,
	outstanding_6_mos_to_2_yrs_amt NUMERIC,
	outstanding_2_5_yrs_cnt NUMERIC,
	outstanding_2_5_yrs_amt NUMERIC,
	outstanding_5_10_yrs_cnt NUMERIC,
	outstanding_5_10_yrs_amt NUMERIC,
	outstanding_over_10_yrs_cnt NUMERIC,
	outstanding_over_10_yrs_amt NUMERIC,
	demand_deposit_redemptions_cnt NUMERIC,
	demand_deposit_redemptions_amt NUMERIC,
	time_deposit_redemptions_cnt NUMERIC,
	time_deposit_redemptions_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.slgs_securities IS 'State and Local Government Series Securities (Non-Marketable). Each row provides a recap of State and Local Government Series (SLGS) transaction and balance activity updated daily including subscriptions, cancellations, issues, outstanding, and redemptions of non-marketable SLGS securities.';

COMMENT ON COLUMN treasury.slgs_securities.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.slgs_securities.new_subscriptions_cnt IS 'The total number of new requests for SLGS securities.';

COMMENT ON COLUMN treasury.slgs_securities.new_subscriptions_amt IS 'The total amount from new requests for SLGS securities.';

COMMENT ON COLUMN treasury.slgs_securities.cancelled_subscriptions_cnt IS 'The total number of cancelled requests for SLGS securities.';

COMMENT ON COLUMN treasury.slgs_securities.cancelled_subscriptions_amt IS 'The total amount from cancelled requests for SLGS securities.';

COMMENT ON COLUMN treasury.slgs_securities.issues_0_3_mos_cnt IS 'The total number of securities with 0 to 3 months to maturity issued for the period.';

COMMENT ON COLUMN treasury.slgs_securities.issues_0_3_mos_amt IS 'The total dollar amount of securities with 0 to 3 months to maturity issued for the period.';

COMMENT ON COLUMN treasury.slgs_securities.issues_3_6_mos_cnt IS 'The total number of securities with 3 to 6 months to maturity issued for the period.';

COMMENT ON COLUMN treasury.slgs_securities.issues_3_6_mos_amt IS 'The total dollar amount of securities with 3 to 6 months to maturity issued for the period.';

COMMENT ON COLUMN treasury.slgs_securities.issues_6_mos_to_2_yrs_cnt IS 'The total number of securities with 6 months to 2 years to maturity issued for the period.';

COMMENT ON COLUMN treasury.slgs_securities.issues_6_mos_to_2_yrs_amt IS 'The total dollar amount of securities with 6 months to 2 years to maturity issued for the period.';

COMMENT ON COLUMN treasury.slgs_securities.issues_2_5_yrs_cnt IS 'The total number of securities with 2 to 5 years to maturity issued for the period.';

COMMENT ON COLUMN treasury.slgs_securities.issues_2_5_yrs_amt IS 'The total dollar amount of securities with 2 to 5 years to maturity issued for the period.';

COMMENT ON COLUMN treasury.slgs_securities.issues_5_10_yrs_cnt IS 'The total number of securities with 5 to 10 years to maturity issued for the period.';

COMMENT ON COLUMN treasury.slgs_securities.issues_5_10_yrs_amt IS 'The total dollar amount of securities with 5 to 10 years to maturity issued for the period.';

COMMENT ON COLUMN treasury.slgs_securities.issues_over_10_yrs_cnt IS 'The total number of securities with more than 10 years to maturity issued for the period.';

COMMENT ON COLUMN treasury.slgs_securities.issues_over_10_yrs_amt IS 'The total dollar amount of securities with more than 10 years to maturity issued for the period.';

COMMENT ON COLUMN treasury.slgs_securities.outstanding_0_3_mos_cnt IS 'The total number of securities with 0 to 3 months to maturity that have yet to mature or be redeemed for the period.';

COMMENT ON COLUMN treasury.slgs_securities.outstanding_0_3_mos_amt IS 'The total dollar amount of securities with 0 to 3 months to maturity that have yet to mature or be redeemed for the period.';

COMMENT ON COLUMN treasury.slgs_securities.outstanding_3_6_mos_cnt IS 'The total number of securities with 3 to 6 months to maturity that have yet to mature or be redeemed for the period.';

COMMENT ON COLUMN treasury.slgs_securities.outstanding_3_6_mos_amt IS 'The total dollar amount of securities with 3 to 6 months to maturity that have yet to mature or be redeemed for the period.';

COMMENT ON COLUMN treasury.slgs_securities.outstanding_6_mos_to_2_yrs_cnt IS 'The total number of securities with 6 months to 2 years to maturity that have yet to mature or be redeemed for the period.';

COMMENT ON COLUMN treasury.slgs_securities.outstanding_6_mos_to_2_yrs_amt IS 'The total dollar amount of securities with 6 months to 2 years to maturity that have yet to mature or be redeemed for the period.';

COMMENT ON COLUMN treasury.slgs_securities.outstanding_2_5_yrs_cnt IS 'The total number of securities with 2 to 5 years to maturity that have yet to mature or be redeemed for the period.';

COMMENT ON COLUMN treasury.slgs_securities.outstanding_2_5_yrs_amt IS 'The total dollar amount of securities with 2 to 5 years to maturity that have yet to mature or be redeemed for the period.';

COMMENT ON COLUMN treasury.slgs_securities.outstanding_5_10_yrs_cnt IS 'The total number of securities with 5 to 10 years to maturity that have yet to mature or be redeemed for the period.';

COMMENT ON COLUMN treasury.slgs_securities.outstanding_5_10_yrs_amt IS 'The total dollar amount of securities with 5 to 10 years to maturity that have yet to mature or be redeemed for the period.';

COMMENT ON COLUMN treasury.slgs_securities.outstanding_over_10_yrs_cnt IS 'The total number of securities with more than 10 years to maturity that have yet to mature or be redeemed for the period.';

COMMENT ON COLUMN treasury.slgs_securities.outstanding_over_10_yrs_amt IS 'The total dollar amount of securities with more than 10 years to maturity that have yet to mature or be redeemed for the period.';

COMMENT ON COLUMN treasury.slgs_securities.demand_deposit_redemptions_cnt IS 'The total count of demand deposit securities paid to customers.';

COMMENT ON COLUMN treasury.slgs_securities.demand_deposit_redemptions_amt IS 'The total dollar amount of demand deposit securities paid to customers.';

COMMENT ON COLUMN treasury.slgs_securities.time_deposit_redemptions_cnt IS 'The total count of time deposit securities paid to customers..';

COMMENT ON COLUMN treasury.slgs_securities.time_deposit_redemptions_amt IS 'The total dollar amount of time deposit securities paid to customers.';

COMMENT ON COLUMN treasury.slgs_securities.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.slgs_statistics (
	record_date DATE,
	security_type TEXT,
	security_type_desc TEXT,
	securities_outstanding_cnt NUMERIC,
	principal_outstanding_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.slgs_statistics IS 'Monthly State and Local Government Series (SLGS) Securities Program. Each row represents SLGS securities outstanding and principal outstanding by security type.';

COMMENT ON COLUMN treasury.slgs_statistics.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.slgs_statistics.security_type IS 'Time or Demand Deposit Securities';

COMMENT ON COLUMN treasury.slgs_statistics.security_type_desc IS 'Notes, Bonds, Certificate of Indebtedness, or Demand Deposits';

COMMENT ON COLUMN treasury.slgs_statistics.securities_outstanding_cnt IS 'Number of securities outstanding';

COMMENT ON COLUMN treasury.slgs_statistics.principal_outstanding_amt IS 'Principal amount of securities outstanding';

COMMENT ON COLUMN treasury.slgs_statistics.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.slgs_time_deposit_rates (
	record_date DATE,
	"from" TEXT,
	through TEXT,
	rate NUMERIC,
	src_line_nbr BIGINT
);

CREATE INDEX IF NOT EXISTS slgs_time_deposit_rates_record_date_idx ON treasury.slgs_time_deposit_rates (record_date);

COMMENT ON TABLE treasury.slgs_time_deposit_rates IS 'Time Deposit Rate. Each row represents the time deposit rates for the security life as indicated by the From and Through fields.';

COMMENT ON COLUMN treasury.slgs_time_deposit_rates.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.slgs_time_deposit_rates."from" IS 'The beginning of security life in years and months.';

COMMENT ON COLUMN treasury.slgs_time_deposit_rates.through IS 'The end of security life in years and months.';

COMMENT ON COLUMN treasury.slgs_time_deposit_rates.rate IS 'The interest rate earned on time deposit securities for specified security life.';

COMMENT ON COLUMN treasury.slgs_time_deposit_rates.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.social_insurance (
	record_date DATE,
	program_desc TEXT,
	account_desc TEXT,
	participant_grp_desc TEXT,
	projection_tril_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.social_insurance IS 'Statements of Social Insurance. Each row represents the projection amount in trillions for the associated Participant Group, Account, and Program in a given fiscal year.';

COMMENT ON COLUMN treasury.social_insurance.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.social_insurance.program_desc IS 'Full name of the program, with common shorthand in parentheses. Since 2016, Railroad Retirement and Black Lung are represented together under Other. Social Insurance Summary represents the summary table found at the bottom of each SOSI.';

COMMENT ON COLUMN treasury.social_insurance.account_desc IS 'Either Revenue, Expenditures for scheduled future benefits, or Present value of the difference between future revenue and future expenditures. Starting in 2019, the General Fund transfer for the estimated future revenue of Medicare Parts B and D has been included in Revenue, and Eliminations of such transfers are reported so that there is no effect on net totals.';

COMMENT ON COLUMN treasury.social_insurance.participant_grp_desc IS 'Either participants who have attained eligibility, participants who have not attained eligibility, or future participants. Eligibility criteria vary by program.';

COMMENT ON COLUMN treasury.social_insurance.projection_tril_amt IS 'Amount of the 75-year (except for Black Lung) projection for the program, account, and participant group in the fiscal year associated with record_date. If account_desc is Present value of the difference between future revenue and future expenditures, a positive amount represents revenue in excess of expenditures, while a negative amount represents expenditures in excess of revenue.';

COMMENT ON COLUMN treasury.social_insurance.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.sport_fish_restoration_boating_trust_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.sport_fish_restoration_boating_trust_fund_expected IS 'Sport Fish Restoration and Boating Trust Fund Sport Fish Expected Cond. and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_expected.fiscal_year_expected_thous_amt IS 'Amount associated with Line Item Description Or Code. (in Thousands)';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.sport_fish_restoration_boating_trust_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	line_item_desc TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.sport_fish_restoration_boating_trust_fund_results IS 'Sport Fish Restoration and Boating Trust Fund Sport Fish Restoration Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_results.line_item_desc IS 'Description of operating, budget, or other line item.';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.sport_fish_restoration_boating_trust_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.statement_net_cost (
	record_date DATE,
	stmt_fiscal_year SMALLINT,
	restmt_flag TEXT,
	agency_nm TEXT,
	gross_cost_bil_amt NUMERIC,
	earned_revenue_bil_amt NUMERIC,
	subtotal_bil_amt NUMERIC,
	change_assumptions_bil_amt NUMERIC,
	net_cost_bil_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.statement_net_cost IS 'Statements of Net Cost. Each row represents a significant entity and their associated gross cost, earned revenue, gain or loss from changes in assumptions, and net cost.';

COMMENT ON COLUMN treasury.statement_net_cost.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.statement_net_cost.stmt_fiscal_year IS 'The fiscal year of the Statement. The federal government fiscal year runs from October 1 to September 30. For restatements, the year will be the previous fiscal year compared to the record_fiscal_year.';

COMMENT ON COLUMN treasury.statement_net_cost.restmt_flag IS 'Either a Y denoting that the line item is a restatement or a N denoting that the line item is the original.';

COMMENT ON COLUMN treasury.statement_net_cost.agency_nm IS 'Name of the agency';

COMMENT ON COLUMN treasury.statement_net_cost.gross_cost_bil_amt IS 'Full cost of all the departments and entities excluding gain or loss from changes in assumptions. These costs are assigned on a cause-and-effect basis, or reasonably allocated to the corresponding entities.';

COMMENT ON COLUMN treasury.statement_net_cost.earned_revenue_bil_amt IS 'Exchange revenue resulting from the government providing goods and services to the public at a price.';

COMMENT ON COLUMN treasury.statement_net_cost.subtotal_bil_amt IS 'Computed by subtracting earned revenue from gross cost.';

COMMENT ON COLUMN treasury.statement_net_cost.change_assumptions_bil_amt IS 'Gain or loss from changes in long-term assumptions used to measure the liabilities reported for federal civilian and military employee pensions, OPEB, and ORB, including veterans'' compensation.';

COMMENT ON COLUMN treasury.statement_net_cost.net_cost_bil_amt IS 'Computed by subtracting earned revenue from gross cost, adjusted by the gain or loss from changes in assumptions.';

COMMENT ON COLUMN treasury.statement_net_cost.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_annual_table_1 (
	record_date DATE,
	table_nm TEXT,
	from_and_including TEXT,
	up_to_but_not_including TEXT,
	fiscal_year SMALLINT,
	fiscal_year_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_annual_table_1 IS 'Range of Maturities. Each row represents the average market yield on Treasury securities and its effective interval.';

COMMENT ON COLUMN treasury.tcir_annual_table_1.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_annual_table_1.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_annual_table_1.from_and_including IS 'The start and period of each interval.';

COMMENT ON COLUMN treasury.tcir_annual_table_1.up_to_but_not_including IS 'The interval runs up to this point but does not include it. The beginning of the following interval.';

COMMENT ON COLUMN treasury.tcir_annual_table_1.fiscal_year IS 'The fiscal year in which the rate is effective.';

COMMENT ON COLUMN treasury.tcir_annual_table_1.fiscal_year_rate IS 'The average market yield on Treasury securities effective for the fiscal year at each interval. Expressed in percentages.';

COMMENT ON COLUMN treasury.tcir_annual_table_1.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_annual_table_2 (
	record_date DATE,
	table_nm TEXT,
	rate_desc TEXT,
	fiscal_year SMALLINT,
	fiscal_year_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_annual_table_2 IS 'Small Reclamation Project Act. Each row represents the previous single rate methodology for grandfathered projects (Public Law 84-984, Section 5(c)(2)) for each fiscal year.';

COMMENT ON COLUMN treasury.tcir_annual_table_2.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_annual_table_2.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_annual_table_2.rate_desc IS 'The description for which the certified interest rates are applicable.';

COMMENT ON COLUMN treasury.tcir_annual_table_2.fiscal_year IS 'The fiscal year in which the rate is effective.';

COMMENT ON COLUMN treasury.tcir_annual_table_2.fiscal_year_rate IS 'The certified interest rate applicable for the fiscal year for specified legislation.';

COMMENT ON COLUMN treasury.tcir_annual_table_2.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_annual_table_3 (
	record_date DATE,
	table_nm TEXT,
	legislation TEXT,
	fiscal_year SMALLINT,
	fiscal_year_rate TEXT,
	adj_rate_nearest_eighth_pct TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_annual_table_3 IS 'U.S. Army Corps of Engineers. Each row represents the interest rate for each fiscal year applicable to the legislation listed.';

COMMENT ON COLUMN treasury.tcir_annual_table_3.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_annual_table_3.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_annual_table_3.legislation IS 'The legislation for which the certified interest rates are applicable.';

COMMENT ON COLUMN treasury.tcir_annual_table_3.fiscal_year IS 'The fiscal year in which the rate is effective.';

COMMENT ON COLUMN treasury.tcir_annual_table_3.fiscal_year_rate IS 'The certified interest rate applicable for the fiscal year for specified legislation.';

COMMENT ON COLUMN treasury.tcir_annual_table_3.adj_rate_nearest_eighth_pct IS 'The certified interest rate adjusted to the nearest eighth of a percent applicable for the fiscal year for specified legislation.';

COMMENT ON COLUMN treasury.tcir_annual_table_3.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_annual_table_4 (
	record_date DATE,
	table_nm TEXT,
	reclamation_activities TEXT,
	fiscal_year SMALLINT,
	fiscal_year_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_annual_table_4 IS 'Bureau of Reclamation. Each row represents the interest rate for each fiscal year applicable to the reclamation activies listed.';

COMMENT ON COLUMN treasury.tcir_annual_table_4.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_annual_table_4.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_annual_table_4.reclamation_activities IS 'The reclamation activities for which the certified interest rates are applicable.';

COMMENT ON COLUMN treasury.tcir_annual_table_4.fiscal_year IS 'The fiscal year in which the rate is effective.';

COMMENT ON COLUMN treasury.tcir_annual_table_4.fiscal_year_rate IS 'The certified interest rate applicable for the fiscal year for specified reclamation activites.';

COMMENT ON COLUMN treasury.tcir_annual_table_4.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_annual_table_5 (
	record_date DATE,
	table_nm TEXT,
	fiscal_year SMALLINT,
	fiscal_year_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_annual_table_5 IS 'Mid-Dakota Rural Water System Act. Each row represents the interest rate for each fiscal year.';

COMMENT ON COLUMN treasury.tcir_annual_table_5.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_annual_table_5.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_annual_table_5.fiscal_year IS 'The fiscal year in which the rate is effective.';

COMMENT ON COLUMN treasury.tcir_annual_table_5.fiscal_year_rate IS 'The certified interest rate applicable for the fiscal year for specified legislation.';

COMMENT ON COLUMN treasury.tcir_annual_table_5.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_annual_table_6 (
	record_date DATE,
	table_nm TEXT,
	legislation TEXT,
	calendar_year SMALLINT,
	calendar_year_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_annual_table_6 IS 'Merchant Marine Act. Each row represents the interest rate for each calendar year.';

COMMENT ON COLUMN treasury.tcir_annual_table_6.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_annual_table_6.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_annual_table_6.legislation IS 'The legislation for which the certified interest rates are applicable.';

COMMENT ON COLUMN treasury.tcir_annual_table_6.calendar_year IS 'The calendar year in which the rate is effective.';

COMMENT ON COLUMN treasury.tcir_annual_table_6.calendar_year_rate IS 'The certified interest rate applicable for the calendar year for specified legislation.';

COMMENT ON COLUMN treasury.tcir_annual_table_6.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_annual_table_7 (
	record_date DATE,
	table_nm TEXT,
	legislation TEXT,
	calendar_year SMALLINT,
	calendar_year_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_annual_table_7 IS 'Other Specific Legislation - Calendar Year. Each row represents the interest rate for each calendar year applicable to the legislation listed.';

COMMENT ON COLUMN treasury.tcir_annual_table_7.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_annual_table_7.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_annual_table_7.legislation IS 'The legislation for which the certified interest rates are applicable.';

COMMENT ON COLUMN treasury.tcir_annual_table_7.calendar_year IS 'The calendar year in which the rate is effective.';

COMMENT ON COLUMN treasury.tcir_annual_table_7.calendar_year_rate IS 'The certified interest rate applicable for the calendar year for specified legislation.';

COMMENT ON COLUMN treasury.tcir_annual_table_7.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_annual_table_8 (
	record_date DATE,
	table_nm TEXT,
	legislation TEXT,
	fiscal_year SMALLINT,
	fiscal_year_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_annual_table_8 IS 'Other Specific Legislation - Fiscal Year. Each row represents the interest rate for each fiscal year applicable to the legislation listed.';

COMMENT ON COLUMN treasury.tcir_annual_table_8.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_annual_table_8.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_annual_table_8.legislation IS 'The legislation for which the certified interest rates are applicable.';

COMMENT ON COLUMN treasury.tcir_annual_table_8.fiscal_year IS 'The fiscal year in which the rate is effective.';

COMMENT ON COLUMN treasury.tcir_annual_table_8.fiscal_year_rate IS 'The certified interest rate applicable for the fiscal year for specified legislation.';

COMMENT ON COLUMN treasury.tcir_annual_table_8.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_annual_table_9 (
	record_date DATE,
	table_nm TEXT,
	rate_desc TEXT,
	fiscal_year SMALLINT,
	fiscal_year_rate TEXT,
	adj_rate_nearest_eighth_pct TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_annual_table_9 IS 'Power Marketing Administration. Each row represents the interest rate for each fiscal year applicable to the legislation section listed.';

COMMENT ON COLUMN treasury.tcir_annual_table_9.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_annual_table_9.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_annual_table_9.rate_desc IS 'The description for which the certified interest rates are applicable.';

COMMENT ON COLUMN treasury.tcir_annual_table_9.fiscal_year IS 'The fiscal year in which the rate is effective.';

COMMENT ON COLUMN treasury.tcir_annual_table_9.fiscal_year_rate IS 'The certified interest rate applicable for the fiscal year for specified description.';

COMMENT ON COLUMN treasury.tcir_annual_table_9.adj_rate_nearest_eighth_pct IS 'The certified interest rate adjusted to the nearest eighth of a percent applicable for the fiscal year for specified legislation.';

COMMENT ON COLUMN treasury.tcir_annual_table_9.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_monthly_table_1 (
	record_date DATE,
	table_nm TEXT,
	maturity TEXT,
	previous_month_year TEXT,
	rate_used_for_prev_month_year TEXT,
	current_month_year TEXT,
	rate_ind_for_curr_month_year TEXT,
	rate_change TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_monthly_table_1 IS 'Month Year Specific Maturities. Each row represents the rate used for the previous month, the indicated rate for the current month and the changes between the two months for a given maturity date.';

COMMENT ON COLUMN treasury.tcir_monthly_table_1.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_monthly_table_1.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_monthly_table_1.maturity IS 'Time frame/Maturity of the interest rate';

COMMENT ON COLUMN treasury.tcir_monthly_table_1.previous_month_year IS 'Represents the previous month and year based on the date of the file received.';

COMMENT ON COLUMN treasury.tcir_monthly_table_1.rate_used_for_prev_month_year IS 'Certified Interest Rates used for the previous month';

COMMENT ON COLUMN treasury.tcir_monthly_table_1.current_month_year IS 'Represents the current month and year based on the date of the file received.';

COMMENT ON COLUMN treasury.tcir_monthly_table_1.rate_ind_for_curr_month_year IS 'Certified interest rate for the current month.';

COMMENT ON COLUMN treasury.tcir_monthly_table_1.rate_change IS 'Represents the change in rate between the previous and current months';

COMMENT ON COLUMN treasury.tcir_monthly_table_1.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_monthly_table_2 (
	record_date DATE,
	table_nm TEXT,
	from_and_including TEXT,
	up_to_but_not_including TEXT,
	monthly_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_monthly_table_2 IS 'Month Year Range of Maturities. Each row represents the certified interest rates for Treasury loans for a certain date range.';

COMMENT ON COLUMN treasury.tcir_monthly_table_2.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_monthly_table_2.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_monthly_table_2.from_and_including IS 'The start and period of each interval.';

COMMENT ON COLUMN treasury.tcir_monthly_table_2.up_to_but_not_including IS 'The interval runs up to this point but does not include it. The beginning of the following interval.';

COMMENT ON COLUMN treasury.tcir_monthly_table_2.monthly_rate IS 'The certified interest rates for Treasury loans for a certain date range. Expressed in percentages.';

COMMENT ON COLUMN treasury.tcir_monthly_table_2.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_monthly_table_3 (
	record_date DATE,
	table_nm TEXT,
	legislation TEXT,
	monthly_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_monthly_table_3 IS 'Month Year Other Treasury Borrowing Authorities. Each row represents the applicable interest rates in accordance with legislation for a specific month.';

COMMENT ON COLUMN treasury.tcir_monthly_table_3.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_monthly_table_3.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_monthly_table_3.legislation IS 'The legislation for which the certified interest rates are applicable.';

COMMENT ON COLUMN treasury.tcir_monthly_table_3.monthly_rate IS 'The certified interest rate applicable for the month for a specified legislation.';

COMMENT ON COLUMN treasury.tcir_monthly_table_3.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_monthly_table_4 (
	record_date DATE,
	table_nm TEXT,
	from_and_including TEXT,
	up_to_but_not_including TEXT,
	monthly_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_monthly_table_4 IS 'Month Year Guam Development Fund Act. Each row represents the certified interest rates specific to the Guam Development Fund Act for a certain date range.';

COMMENT ON COLUMN treasury.tcir_monthly_table_4.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_monthly_table_4.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_monthly_table_4.from_and_including IS 'The start and period of each interval.';

COMMENT ON COLUMN treasury.tcir_monthly_table_4.up_to_but_not_including IS 'The interval runs up to this point but does not include it. The beginning of the following interval.';

COMMENT ON COLUMN treasury.tcir_monthly_table_4.monthly_rate IS 'The certified interest rates for the Guam Development Fund Act for a certain date range. Expressed in percentages.';

COMMENT ON COLUMN treasury.tcir_monthly_table_4.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_monthly_table_5 (
	record_date DATE,
	table_nm TEXT,
	provision TEXT,
	notes TEXT,
	month_of TEXT,
	from_and_including TEXT,
	up_to_but_not_including TEXT,
	monthly_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_monthly_table_5 IS 'Month Year Department of Defense Arms Export Control Act. Each row represents the certified interest rates for the Department of Defense Arms Export Control for a certain date range.';

COMMENT ON COLUMN treasury.tcir_monthly_table_5.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_monthly_table_5.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_monthly_table_5.provision IS 'Represents the name of the provision under the Department of Defense Arms Export Control Act';

COMMENT ON COLUMN treasury.tcir_monthly_table_5.notes IS 'Provides additional context on the provision that the rate is representing';

COMMENT ON COLUMN treasury.tcir_monthly_table_5.month_of IS 'Describes the month the rate is representing.';

COMMENT ON COLUMN treasury.tcir_monthly_table_5.from_and_including IS 'The start and period of each interval.';

COMMENT ON COLUMN treasury.tcir_monthly_table_5.up_to_but_not_including IS 'The interval runs up to this point but does not include it. The beginning of the following interval.';

COMMENT ON COLUMN treasury.tcir_monthly_table_5.monthly_rate IS 'The certified interest rates for the Department of Defense Arms Export Control Act for a certain date range. Expressed in percentages.';

COMMENT ON COLUMN treasury.tcir_monthly_table_5.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_monthly_table_6 (
	record_date DATE,
	table_nm TEXT,
	legislation TEXT,
	monthly_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_monthly_table_6 IS 'Month Year Other Specific Legislation. Each row represents the applicable interest rates in accordance with other specific legislation for a given month.';

COMMENT ON COLUMN treasury.tcir_monthly_table_6.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_monthly_table_6.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_monthly_table_6.legislation IS 'The legislation for which the certified interest rates are applicable.';

COMMENT ON COLUMN treasury.tcir_monthly_table_6.monthly_rate IS 'The certified interest rate applicable for the month for a specified legislation.';

COMMENT ON COLUMN treasury.tcir_monthly_table_6.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_quarterly_table_1 (
	record_date DATE,
	table_nm TEXT,
	month TEXT,
	year SMALLINT,
	dollar_amt_sold NUMERIC,
	avg_yield_to_maturity TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_quarterly_table_1 IS 'Interest Rates for the Reclamation Reform Act of 1982. Each row represents the dollar amount sold and the avg yield to maturity by month and year.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_1.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_1.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_1.month IS 'The month name associated to the quarter for the fiscal year.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_1.year IS 'The fiscal year.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_1.dollar_amt_sold IS 'This is the dollar amount sold for that month and year. Expressed in ($000)';

COMMENT ON COLUMN treasury.tcir_quarterly_table_1.avg_yield_to_maturity IS 'The average market yield to maturity for that month and year. Expressed in percentages.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_1.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_quarterly_table_2a (
	record_date DATE,
	table_nm TEXT,
	legislation TEXT,
	effective_date_range TEXT,
	quarterly_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_quarterly_table_2a IS 'Interest Rates for Specific Legislation 1. Each row represents the applicable interest rates in accordance with legislation for each quarterly ending period.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_2a.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_2a.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_2a.legislation IS 'The legislation for which the certified interest rates are applicable';

COMMENT ON COLUMN treasury.tcir_quarterly_table_2a.effective_date_range IS 'The date range for which the quarterly rate is effective.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_2a.quarterly_rate IS 'The quarterly interest rate certified by Treasury for the listed legislation which is effective during the dates listed.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_2a.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_quarterly_table_2b (
	record_date DATE,
	table_nm TEXT,
	legislation TEXT,
	effective_date_range TEXT,
	quarterly_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_quarterly_table_2b IS 'Interest Rates for Specific Legislation 2. Each row represents the applicable interest rates in accordance with legislation for each effective quarterly period.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_2b.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_2b.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_2b.legislation IS 'The legislation for which the certified interest rates are applicable';

COMMENT ON COLUMN treasury.tcir_quarterly_table_2b.effective_date_range IS 'The date range for which the quarterly rate is effective.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_2b.quarterly_rate IS 'The quarterly interest rate certified by Treasury for the listed legislation which is effective during the dates listed.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_2b.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_quarterly_table_3 (
	record_date DATE,
	table_nm TEXT,
	term TEXT,
	maturity_or_next_int_reset_dt DATE,
	applicable_treasury_rate TEXT,
	rate_adjustment TEXT,
	contract_int_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_quarterly_table_3 IS 'Interest Rates for National Consumer Cooperative Bank. Each row represents three different applicable interest rates for the national consumer cooperative bank by term and the maturity or next interest reset date.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_3.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_3.table_nm IS 'The name of the data table.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_3.term IS 'Represents the certified interest rates during a specific time frame.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_3.maturity_or_next_int_reset_dt IS 'Date when the certified interest rate is mature or due to be reset.';

COMMENT ON COLUMN treasury.tcir_quarterly_table_3.applicable_treasury_rate IS 'Applicable Treasury interest rate at for that term';

COMMENT ON COLUMN treasury.tcir_quarterly_table_3.rate_adjustment IS 'Certified interest adjustment rate applicable for that term';

COMMENT ON COLUMN treasury.tcir_quarterly_table_3.contract_int_rate IS 'Certified contract interest rate applicable for that term';

COMMENT ON COLUMN treasury.tcir_quarterly_table_3.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tcir_semi_annual (
	record_date DATE,
	legislation TEXT,
	effective_start_date DATE,
	effective_date_range TEXT,
	calendar_year_rate TEXT,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tcir_semi_annual IS 'Semi-Annual Interest Rate Certification. Each row represents the interest rate certified by Treasury which is effective for the date range and legislation listed.';

COMMENT ON COLUMN treasury.tcir_semi_annual.record_date IS 'The date that rate data was updated.';

COMMENT ON COLUMN treasury.tcir_semi_annual.legislation IS 'The legislation for which the certified interest rates are applicable.';

COMMENT ON COLUMN treasury.tcir_semi_annual.effective_start_date IS 'The start date of the associated effective date range.';

COMMENT ON COLUMN treasury.tcir_semi_annual.effective_date_range IS 'The date range for which the calendar year rate is effective.';

COMMENT ON COLUMN treasury.tcir_semi_annual.calendar_year_rate IS 'The calendar year interest rate certified by Treasury for the listed legislation which is effective during the dates listed.';

COMMENT ON COLUMN treasury.tcir_semi_annual.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tips_cpi_data_detail (
	cusip TEXT,
	original_issue_date DATE,
	index_date DATE,
	ref_cpi NUMERIC,
	index_ratio NUMERIC,
	pdf_link TEXT,
	xml_link TEXT
);

CREATE INDEX IF NOT EXISTS tips_cpi_data_detail_index_date_idx ON treasury.tips_cpi_data_detail (index_date);

COMMENT ON TABLE treasury.tips_cpi_data_detail IS 'Reference CPI Numbers and Daily Index Ratios Details Table. Each row represents the reference CPI and index ratio by index date corresponding to each CUSIP.';

COMMENT ON COLUMN treasury.tips_cpi_data_detail.cusip IS 'A unique nine-character combination assigned to the security being announced/auctioned. They are provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association.';

COMMENT ON COLUMN treasury.tips_cpi_data_detail.original_issue_date IS 'Date when security being announced/auctioned is delivered to the investor in exchange for payment';

COMMENT ON COLUMN treasury.tips_cpi_data_detail.index_date IS 'The date which denotes the index ratio.';

COMMENT ON COLUMN treasury.tips_cpi_data_detail.ref_cpi IS 'The daily reference CPI on the index date of a security.';

COMMENT ON COLUMN treasury.tips_cpi_data_detail.index_ratio IS 'A field calculated by dividing the reference CPI on the issue date of the security by the reference CPI on the original dated date of the security being announced/auctioned. Applies only to Treasury Inflation Protected Securities (TIPS).';

COMMENT ON COLUMN treasury.tips_cpi_data_detail.pdf_link IS 'The file name used for a Treasury Inflation-Protected Securities (TIPS) Ref CPI and Index Ratios PDF.';

COMMENT ON COLUMN treasury.tips_cpi_data_detail.xml_link IS 'The file name used for a Treasury Inflation-Protected Securities (TIPS) Ref CPI and Index Ratios XML.';

CREATE TABLE IF NOT EXISTS treasury.tips_cpi_data_detail_v2 (
	cusip TEXT,
	original_issue_date DATE,
	index_date DATE,
	ref_cpi NUMERIC,
	index_ratio NUMERIC,
	pdf_link TEXT,
	xml_link TEXT
);

COMMENT ON TABLE treasury.tips_cpi_data_detail_v2 IS 'Reference CPI Numbers and Daily Index Ratios Details Table (Updated). Each row represents the reference CPI and index ratio by index date corresponding to each CUSIP.';

COMMENT ON COLUMN treasury.tips_cpi_data_detail_v2.cusip IS 'A unique nine-character combination assigned to the security being announced/auctioned. They are provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association.';

COMMENT ON COLUMN treasury.tips_cpi_data_detail_v2.original_issue_date IS 'Date when security being announced/auctioned is delivered to the investor in exchange for payment';

COMMENT ON COLUMN treasury.tips_cpi_data_detail_v2.index_date IS 'The date which denotes the index ratio.';

COMMENT ON COLUMN treasury.tips_cpi_data_detail_v2.ref_cpi IS 'The daily reference CPI on the index date of a security.';

COMMENT ON COLUMN treasury.tips_cpi_data_detail_v2.index_ratio IS 'A field calculated by dividing the reference CPI on the issue date of the security by the reference CPI on the original dated date of the security being announced/auctioned. Applies only to Treasury Inflation Protected Securities (TIPS).';

COMMENT ON COLUMN treasury.tips_cpi_data_detail_v2.pdf_link IS 'The file name used for a Treasury Inflation-Protected Securities (TIPS) Ref CPI and Index Ratios PDF.';

COMMENT ON COLUMN treasury.tips_cpi_data_detail_v2.xml_link IS 'The file name used for a Treasury Inflation-Protected Securities (TIPS) Ref CPI and Index Ratios XML.';

CREATE TABLE IF NOT EXISTS treasury.tips_cpi_data_summary (
	cusip TEXT,
	interest_rate NUMERIC,
	security_term TEXT,
	original_auction_date DATE,
	maturity_date DATE,
	series TEXT,
	original_issue_date DATE,
	dated_date DATE,
	ref_cpi_on_dated_date NUMERIC,
	additional_issue_date TEXT
);

COMMENT ON TABLE treasury.tips_cpi_data_summary IS 'Reference CPI Numbers and Daily Index Ratios Summary Table. Each row represents the overarching security information corresponding to each cusip.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary.cusip IS 'A unique nine-character combination assigned to the security being announced/auctioned. They are provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary.interest_rate IS 'Coupon rate or annual percentage rate paid on face value of security.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary.security_term IS 'The term of the security.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary.original_auction_date IS 'This is the date on which the auction of the security being announced/auctioned is held.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary.maturity_date IS 'Date which the face value, or inflation-adjusted principal of the security being announced/auctioned is paid to investor. Security also ceases to earn interest on this date.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary.series IS 'Description used to identify securities by maturity date. The series consist of one or two letters and the year the security being announced matures.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary.original_issue_date IS 'Date when security being announced/auctioned is delivered to the investor in exchange for payment';

COMMENT ON COLUMN treasury.tips_cpi_data_summary.dated_date IS 'The date that the security being announced/auctioned begins accruing interest.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary.ref_cpi_on_dated_date IS 'The reference CPI on the dated date of a security.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary.additional_issue_date IS 'The date(s) which denotes when additional securities were issued. This column is a text formatted column to accommodate cases in which there are additional issue dates for each CUSIP. If there are no additional issuances, this field will be blank.';

CREATE TABLE IF NOT EXISTS treasury.tips_cpi_data_summary_v2 (
	cusip TEXT,
	interest_rate NUMERIC,
	security_term TEXT,
	comp_auction_close_date DATE,
	maturity_date DATE,
	series TEXT,
	original_issue_date DATE,
	dated_date DATE,
	ref_cpi_on_orig_dated_date NUMERIC,
	issue_date TEXT
);

COMMENT ON TABLE treasury.tips_cpi_data_summary_v2 IS 'Reference CPI Numbers and Daily Index Ratios Summary Table (Updated). Each row represents the overarching security information corresponding to each cusip.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary_v2.cusip IS 'A unique nine-character combination assigned to the security being announced/auctioned. They are provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary_v2.interest_rate IS 'Coupon rate or annual percentage rate paid on face value of security.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary_v2.security_term IS 'The term of the security.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary_v2.comp_auction_close_date IS 'The auction date of the security being announced. The date that competitive bidding closes. Noncompetitive bidding may close prior to the auction date.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary_v2.maturity_date IS 'Date which the face value, or inflation-adjusted principal of the security being announced/auctioned is paid to investor. Security also ceases to earn interest on this date.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary_v2.series IS 'Description used to identify securities by maturity date. The series consist of one or two letters and the year the security being announced matures.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary_v2.original_issue_date IS 'Date when security being announced/auctioned is delivered to the investor in exchange for payment';

COMMENT ON COLUMN treasury.tips_cpi_data_summary_v2.dated_date IS 'The date that the security being announced/auctioned begins accruing interest.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary_v2.ref_cpi_on_orig_dated_date IS 'The reference CPI on the original isssue date of a security.';

COMMENT ON COLUMN treasury.tips_cpi_data_summary_v2.issue_date IS 'The date(s) which denotes when additional securities were issued. This column is a text formatted column to accommodate cases in which there are additional issue dates for each CUSIP. If there are no additional issuances, this field will be blank.';

CREATE TABLE IF NOT EXISTS treasury.title_xii (
	record_date DATE,
	state_nm TEXT,
	interest_rate_pct NUMERIC,
	outstanding_advance_bal NUMERIC,
	advance_auth_month_amt NUMERIC,
	gross_advance_draws_month_amt NUMERIC,
	interest_accrued_fytd_amt NUMERIC,
	interest_paid_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.title_xii IS 'Advances to State Unemployment Funds (Social Security Act Title XII). Each row represents a state''s outstanding borrowing balance, amount they are authorized to borrow for the current month, current month borrowings, interest accrued for current fiscal year, and interest received (only during 09/17-09/30).';

COMMENT ON COLUMN treasury.title_xii.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.title_xii.state_nm IS 'The applicable state''s name that received advances.';

COMMENT ON COLUMN treasury.title_xii.interest_rate_pct IS 'The interest rate on advances set by the quarterly yield amount.';

COMMENT ON COLUMN treasury.title_xii.outstanding_advance_bal IS 'The outstanding advances balance.';

COMMENT ON COLUMN treasury.title_xii.advance_auth_month_amt IS 'The approved amount the state is authorized to receive in advances for the current month.';

COMMENT ON COLUMN treasury.title_xii.gross_advance_draws_month_amt IS 'The gross advances amount received by the state for the current month.';

COMMENT ON COLUMN treasury.title_xii.interest_accrued_fytd_amt IS 'The interest accrued on the outstanding advances balance.';

COMMENT ON COLUMN treasury.title_xii.interest_paid_amt IS 'The interest paid on advances by the applicable state.';

COMMENT ON COLUMN treasury.title_xii.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tma_contract_disputes (
	record_date DATE,
	partner_cd TEXT,
	agency_nm TEXT,
	bal_of_131000_amt NUMERIC,
	bal_of_131900_amt NUMERIC,
	bal_of_590000_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tma_contract_disputes IS 'Contract Disputes Receivables. Each row represents the 020 3101000 (recoveries from Federal Agencies for Settlement of Claims from Contract Disputes) account balances for each agency within the 131000 receivable account, 131900 allowance account, and 590000 revenue account.';

COMMENT ON COLUMN treasury.tma_contract_disputes.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.tma_contract_disputes.partner_cd IS 'The agency identifier code.';

COMMENT ON COLUMN treasury.tma_contract_disputes.agency_nm IS 'The agency name associated with the agency identifier code.';

COMMENT ON COLUMN treasury.tma_contract_disputes.bal_of_131000_amt IS 'The 020 3101000 (recoveries from federal agencies for settlement of claims from contract disputes) account balance within the 131000 receivable account.';

COMMENT ON COLUMN treasury.tma_contract_disputes.bal_of_131900_amt IS 'The 020 3101000 (recoveries from federal agencies for settlement of claims from contract disputes) account balance within the 131900 allowance account.';

COMMENT ON COLUMN treasury.tma_contract_disputes.bal_of_590000_amt IS 'The 020 3101000 (recoveries from federal agencies for settlement of claims from contract disputes) account balance within the 590000 revenue account.';

COMMENT ON COLUMN treasury.tma_contract_disputes.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tma_no_fear (
	record_date DATE,
	partner_cd TEXT,
	agency_nm TEXT,
	bal_of_131000_amt NUMERIC,
	bal_of_590000_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tma_no_fear IS 'No FEAR Act Receivables. Each row represents the 020 3112000 (reimbursements from federal agencies for payments made as the result of discriminatory conduct) account balances for each agency within the 131000 receivable account and 590000 revenue account.';

COMMENT ON COLUMN treasury.tma_no_fear.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.tma_no_fear.partner_cd IS 'The agency identifier code.';

COMMENT ON COLUMN treasury.tma_no_fear.agency_nm IS 'The agency name associated with the agency identifier code.';

COMMENT ON COLUMN treasury.tma_no_fear.bal_of_131000_amt IS 'The 020 3112000 (reimbursements from federal agencies for payments made as the result of discriminatory conduct) account balances within the 131000 receivable account.';

COMMENT ON COLUMN treasury.tma_no_fear.bal_of_590000_amt IS 'The 020 3112000 (reimbursements from federal agencies for payments made as the result of discriminatory conduct) account balances within the the 590000 revenue account.';

COMMENT ON COLUMN treasury.tma_no_fear.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.tma_unclaimed_money (
	record_date DATE,
	agency_nm TEXT,
	agency_location_cd TEXT,
	prev_fy_end_account_bal_amt NUMERIC,
	fytd_account_activity_amt NUMERIC,
	account_bal_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tma_unclaimed_money IS 'Unclaimed Money. Each row represents the 20X6133 (unclaimed moneys) account balance for each agency.';

COMMENT ON COLUMN treasury.tma_unclaimed_money.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.tma_unclaimed_money.agency_nm IS 'Indicates the agency name.';

COMMENT ON COLUMN treasury.tma_unclaimed_money.agency_location_cd IS 'The agency location code (ALC) associated with each agency name.';

COMMENT ON COLUMN treasury.tma_unclaimed_money.prev_fy_end_account_bal_amt IS 'The 20X6133 (unclaimed moneys) account balance from the previous fiscal year end.';

COMMENT ON COLUMN treasury.tma_unclaimed_money.fytd_account_activity_amt IS 'The activity within the 20X6133 (unclaimed moneys) account within the fiscal year.';

COMMENT ON COLUMN treasury.tma_unclaimed_money.account_bal_amt IS 'The 20X6133 (unclaimed moneys) account balance as of the record date.';

COMMENT ON COLUMN treasury.tma_unclaimed_money.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.treasury_offset_program (
	record_date DATE,
	row_index_nbr BIGINT,
	net_offset_cnt BIGINT,
	net_offset_amt NUMERIC,
	mixed_stream TEXT,
	state_or_agency TEXT,
	month_nm TEXT,
	agency_full_cd_nm TEXT,
	net_dms_fee_amt NUMERIC,
	cycle_nbr BIGINT,
	cycle BIGINT,
	cycle_end_dt DATE,
	cycle_start_dt DATE,
	agency_nm TEXT,
	agency_id TEXT,
	agency TEXT,
	agency_site TEXT,
	agency_site_cd TEXT,
	agency_site_id TEXT,
	payment_category TEXT,
	payment_type_cd TEXT,
	payment_agency_nm TEXT,
	payment_type TEXT,
	payment_source TEXT,
	debt_category TEXT,
	payment_agency_id TEXT,
	sent_to_acct_dt DATE,
	fiscal_year SMALLINT,
	fiscal_month SMALLINT,
	offset_cnt BIGINT,
	offset_amt NUMERIC,
	reversal_cnt BIGINT,
	reversal_amt NUMERIC,
	state_cd TEXT,
	reversal_requestor TEXT,
	payment_source_cd TEXT
);

CREATE INDEX IF NOT EXISTS treasury_offset_program_record_date_idx ON treasury.treasury_offset_program (record_date);

COMMENT ON TABLE treasury.treasury_offset_program IS 'Treasury Offset Program. Each row shows various details of the Treasury Offset Program collections for a one-month period for Federal or state agencies.';

COMMENT ON COLUMN treasury.treasury_offset_program.record_date IS 'The date the transaction occurred.';

COMMENT ON COLUMN treasury.treasury_offset_program.row_index_nbr IS 'The numerical position of the specific row within the table.';

COMMENT ON COLUMN treasury.treasury_offset_program.net_offset_cnt IS 'Represents the offset count minus any reversal count.';

COMMENT ON COLUMN treasury.treasury_offset_program.net_offset_amt IS 'Represents the offset amount minus any reversal amount.';

COMMENT ON COLUMN treasury.treasury_offset_program.mixed_stream IS 'Description associated with the Debt Category. This is a combination of debt types and payment sources that resulted in offset. (This is usually meaningful to Fiscal Service leadership and OFAS.)';

COMMENT ON COLUMN treasury.treasury_offset_program.state_or_agency IS 'Type of creditor agency, based on whether the agency is a Federal or state entity and based on the type of debt they refer to the Treasury Offset Program.';

COMMENT ON COLUMN treasury.treasury_offset_program.month_nm IS 'Calendar Month in 3 letter abbreviated form. Based on the sent_to_accounting_dt field.';

COMMENT ON COLUMN treasury.treasury_offset_program.agency_full_cd_nm IS 'The combination of the agency id, agency name, and agency code.';

COMMENT ON COLUMN treasury.treasury_offset_program.net_dms_fee_amt IS 'The total DMS fee Amount. Generally considered revenue to Debt Management Services.';

COMMENT ON COLUMN treasury.treasury_offset_program.cycle_nbr IS 'The number associated with the cycle.';

COMMENT ON COLUMN treasury.treasury_offset_program.cycle IS 'The last 4 digits of the cycle number.';

COMMENT ON COLUMN treasury.treasury_offset_program.cycle_end_dt IS 'The date the cycle ended.';

COMMENT ON COLUMN treasury.treasury_offset_program.cycle_start_dt IS 'The date the cycle started.';

COMMENT ON COLUMN treasury.treasury_offset_program.agency_nm IS 'Name of the agency participating in the Treasury Offset Program.';

COMMENT ON COLUMN treasury.treasury_offset_program.agency_id IS 'Identifier for the agency participating in the Treasury Offset Program.';

COMMENT ON COLUMN treasury.treasury_offset_program.agency IS 'Name of the agency without the agency code participating in the Treasury Offset Program.';

COMMENT ON COLUMN treasury.treasury_offset_program.agency_site IS 'Identifying alpha/numeric field for the Federal or state agency participating in the Treasury Offset Program. Assigned by Treasury.';

COMMENT ON COLUMN treasury.treasury_offset_program.agency_site_cd IS 'The code associated to the agency site typically beginning with a 2 digit number followed by the agency site id.';

COMMENT ON COLUMN treasury.treasury_offset_program.agency_site_id IS 'The 2 digit id associated to the Agency Site.';

COMMENT ON COLUMN treasury.treasury_offset_program.payment_category IS 'Type of Federal or state payment matched against TOP system.';

COMMENT ON COLUMN treasury.treasury_offset_program.payment_type_cd IS 'The payment type code to the payment type description.';

COMMENT ON COLUMN treasury.treasury_offset_program.payment_agency_nm IS 'For the Fiscal Service, a federal agency that certifies payment information in either a check or ACH format and requests payment disbursement by the Fiscal Service. In TOP processing, a payment agency is a Federal or state agency which provides payment files that are used in the Fiscal Services TOP matching process.';

COMMENT ON COLUMN treasury.treasury_offset_program.payment_type IS 'Payment Type: (OCSE use only) This will be a unique TOP code identifying the type of payment being offset or levied, if applicable.';

COMMENT ON COLUMN treasury.treasury_offset_program.payment_source IS 'Federal or state agency that provides the payment file to the match against the TOP System for delinquent debt collection.';

COMMENT ON COLUMN treasury.treasury_offset_program.debt_category IS 'Represents the type of debt (Child Support, Unemployment, Federal Non Tax, etc.).';

COMMENT ON COLUMN treasury.treasury_offset_program.payment_agency_id IS 'The id associated to the payment agency.';

COMMENT ON COLUMN treasury.treasury_offset_program.sent_to_acct_dt IS 'The transaction date the debt was sent to accounting.';

COMMENT ON COLUMN treasury.treasury_offset_program.fiscal_year IS 'The fiscal year extracted from the sent_to_accounting_dt field.';

COMMENT ON COLUMN treasury.treasury_offset_program.fiscal_month IS 'The fiscal Month extracted from the sent_to_accounting_dt field.';

COMMENT ON COLUMN treasury.treasury_offset_program.offset_cnt IS 'The gross number of offsets that occurred.';

COMMENT ON COLUMN treasury.treasury_offset_program.offset_amt IS 'The gross amount of the offsets that occurred.';

COMMENT ON COLUMN treasury.treasury_offset_program.reversal_cnt IS 'The number of both partial and full reversals that occurred.';

COMMENT ON COLUMN treasury.treasury_offset_program.reversal_amt IS 'The partial or full amount of the offsets that was reversed.';

COMMENT ON COLUMN treasury.treasury_offset_program.state_cd IS 'The 2 digit state code associated to a state.';

COMMENT ON COLUMN treasury.treasury_offset_program.reversal_requestor IS 'The name of the requestor associated to the reversal. Either DDM or the Creditor Agency.';

COMMENT ON COLUMN treasury.treasury_offset_program.payment_source_cd IS 'The payment source code for the agency that provides the payment file to the match again the TOP System for delinquent debt collection.';

CREATE TABLE IF NOT EXISTS treasury.treasury_securities_auctions_v2 (
	record_date DATE,
	cusip TEXT,
	security_type TEXT,
	security_desc TEXT,
	comp_auction_close_date DATE,
	comp_auction_close_time TEXT,
	noncomp_auction_close_date DATE,
	noncomp_auction_close_time TEXT,
	issue_date DATE,
	price_per_amt BIGINT,
	maturity_date DATE,
	pdf_filenm_announcemt TEXT,
	pdf_filenm_spec_announcemt TEXT,
	pdf_filenm_comp_results TEXT,
	pdf_filenm_noncomp_results TEXT,
	xml_filenm_announcemt TEXT,
	xml_filenm_comp_results TEXT,
	xml_filenm_noncomp_results TEXT,
	accrued_int NUMERIC,
	accrued_int_per_amount BIGINT,
	adj_accrued_int NUMERIC,
	adj_currently_outstanding NUMERIC,
	adj_price NUMERIC,
	allotted_pct_hi_discnt_margin NUMERIC,
	allotted_high_pctage_decimals BIGINT,
	allotted_pctage_high_rate NUMERIC,
	allotted_pctage_high_yield NUMERIC,
	announcemtd_corpus_cusip TEXT,
	announcemtd_cusip TEXT,
	announcemtd_orig_dated_date DATE,
	announcemtd_orig_issue_date DATE,
	announcemtd_reopening TEXT,
	announcemtd_security_desc TEXT,
	announcemtd_security_type TEXT,
	announcemt_date DATE,
	comp_apprx_amt_remaining BIGINT,
	avg_discnt_margin NUMERIC,
	avg_investment_rate NUMERIC,
	avg_price NUMERIC,
	avg_rate NUMERIC,
	avg_yield NUMERIC,
	bid_to_cover_ratio NUMERIC,
	callable TEXT,
	called_date DATE,
	cash_management_bill TEXT,
	comp_bid_decimals BIGINT,
	comp_bid_expression TEXT,
	comp_discnt_margin_bid_increm NUMERIC,
	comp_rate_bid_increments NUMERIC,
	comp_yield_bid_increments NUMERIC,
	corpus_cusip TEXT,
	cpi_base_reference_period TEXT,
	currently_outstanding BIGINT,
	dated_date DATE,
	dated_date_diff_issue_date TEXT,
	dir_bid_comp_par_awarded BIGINT,
	dir_bid_comp_par_recog BIGINT,
	dir_bid_noncomp_par_awarded BIGINT,
	dir_bid_noncomp_par_recog BIGINT,
	direct_ppt_bids_accepted TEXT,
	direct_ppt_inside_amt TEXT,
	eligible_call_date DATE,
	fima_comp_bids_accepted TEXT,
	fima_included TEXT,
	fima_noncomp_bids_accepted TEXT,
	fima_noncomp_inside_amt TEXT,
	fima_noncomp_par_awarded BIGINT,
	fima_noncomp_par_recog BIGINT,
	first_int_payment_length TEXT,
	floating_rate TEXT,
	int_payment_frequency TEXT,
	grand_total_par_awarded BIGINT,
	grand_total_par_recog BIGINT,
	high_discnt_margin NUMERIC,
	high_rate NUMERIC,
	high_yield NUMERIC,
	frn_index_determination_date DATE,
	frn_index_determination_rate NUMERIC,
	announcemtd_index_ratio NUMERIC,
	index_ratio_on_issue_date NUMERIC,
	indir_bid_comp_par_awarded BIGINT,
	indir_bid_comp_par_recog BIGINT,
	indir_bid_noncomp_par_awarded BIGINT,
	indir_bid_noncomp_recog BIGINT,
	indirct_ppt_bids_accepted TEXT,
	indirct_ppt_inside_amt TEXT,
	inflation_protected TEXT,
	int_rate NUMERIC,
	investment_rate NUMERIC,
	long_short_first_int_payment NUMERIC,
	long_short_first_int_pmt_amt BIGINT,
	low_discnt_margin NUMERIC,
	low_discnt_margin_threshold BIGINT,
	low_investment_rate NUMERIC,
	low_price NUMERIC,
	low_rate NUMERIC,
	low_rate_threshold BIGINT,
	low_yield NUMERIC,
	low_yield_threshold BIGINT,
	maturing_date DATE,
	maturing_securities_type TEXT,
	max_comp_award BIGINT,
	max_noncomp_award BIGINT,
	max_single_bid BIGINT,
	max_recog_single_rate_bid BIGINT,
	max_recog_single_yield_bid BIGINT,
	med__discnt_margin NUMERIC,
	med__discnt_margin_threshold BIGINT,
	med_rate NUMERIC,
	med_rate_threshold BIGINT,
	med_yield NUMERIC,
	med_yield_threshold BIGINT,
	min_strip_amt BIGINT,
	min_bid_amt BIGINT,
	min_to_issue_amt BIGINT,
	multiples_to_bid_amt BIGINT,
	multiples_to_issue_amt BIGINT,
	nlp_exclusion_amt BIGINT,
	nlp_reporting_threshold BIGINT,
	noncomp_bids_accepted TEXT,
	offering_amt NUMERIC,
	original_dated_date DATE,
	original_issue_date DATE,
	original_security_term TEXT,
	high_price NUMERIC,
	pricing_method TEXT,
	prim_deal_bids_accepted TEXT,
	prim_deal_comp_par_awarded BIGINT,
	prim_deal_comp_par_recog BIGINT,
	prim_deal_inside TEXT,
	prim_deal_noncomp_par_awarded BIGINT,
	prim_deal_noncomp_recog BIGINT,
	private_holdings BIGINT,
	announcemtd_ref_cpi NUMERIC,
	ref_cpi_on_issue_date NUMERIC,
	ref_cpi_on_orig_dated_date NUMERIC,
	reopening TEXT,
	retail_noncomp_par_recog BIGINT,
	security_term TEXT,
	security_term_day TEXT,
	security_term_month TEXT,
	security_term_week TEXT,
	security_term_year TEXT,
	series TEXT,
	soma_bids_accepted TEXT,
	soma_holdings BIGINT,
	soma_inside_amt TEXT,
	soma_noncomp_par_awarded BIGINT,
	soma_noncomp_par_recog BIGINT,
	spread NUMERIC,
	std_int_payment NUMERIC,
	std_int_payment_per_amt BIGINT,
	strippable TEXT,
	subtot_comp_inside_awrd BIGINT,
	subtot_comp_outside_awrd BIGINT,
	subtot_comp_inside_recog BIGINT,
	subtot_comp_outside_recog BIGINT,
	subtot_noncomp_inside_awrd BIGINT,
	subtot_noncomp_outside_awrd BIGINT,
	subtot_noncomp_inside_recog BIGINT,
	subtot_noncomp_outside_recog BIGINT,
	technique TEXT,
	t_dir_bid_noncomp_recog BIGINT,
	t_fima_noncomp_par_recog BIGINT,
	t_indir_bid_noncomp_recog BIGINT,
	t_prim_dealer_noncomp_recog BIGINT,
	t_retail_noncomp_par_recog BIGINT,
	t_soma_noncomp_par_recog BIGINT,
	tsubtot_noncomp_inside_recog BIGINT,
	tsubtot_noncomp_outside_recog BIGINT,
	tiin_conversion_factor NUMERIC,
	tiin_convers_factor_per_amt BIGINT,
	total_mkt_amt_outstanding BIGINT,
	total_par_inside_awarded BIGINT,
	total_par_outside_awarded BIGINT,
	total_par_inside_recog BIGINT,
	total_par_outside_recog BIGINT,
	retail_bids_accepted TEXT,
	retail_inside_amt TEXT,
	unadj_accrued_int NUMERIC,
	unadj_price NUMERIC
);

COMMENT ON TABLE treasury.treasury_securities_auctions_v2 IS 'Treasury Securities Auctions Data (Updated). Each row represents a Treasury security being auctioned/announced, which is represented by a unique CUSIP identifier. CUSIP and Issue Date are the unique identifiers. Each CUSIP is provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.cusip IS 'The unique Committee on Uniform Security Identification Procedures (CUSIP) code assigned to each security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.security_type IS 'The type of security (Bill, Note, Bond). Cash Management Bills and indexed securities are further defined by the Type field.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.security_desc IS 'The term and type of security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.comp_auction_close_date IS 'The auction date of the security being announced. The date that competitive bidding closes. Noncompetitive bidding may close prior to the auction date.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.comp_auction_close_time IS 'The time that competitive bidding closes. Competitive bids are no longer accepted after this time.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.noncomp_auction_close_date IS 'The date that noncompetitive bidding closes.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.noncomp_auction_close_time IS 'The time that noncompetitive bidding closes. Noncompetitive bids are no longer accepted after this time.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.issue_date IS 'Date when the security is delivered to the investor in exchange for payment.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.price_per_amt IS 'Face amount used for calculating the price of the security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.maturity_date IS 'The date that the security matures. Date which the face value, or inflation-adjusted principal of the security is paid to the investor. Security also ceases to earn interest on this date.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.pdf_filenm_announcemt IS 'Treasury Offering Announcement PDF filename.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.pdf_filenm_spec_announcemt IS 'The special announcement PDF file name.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.pdf_filenm_comp_results IS 'Treasury Auction Results PDF filename.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.pdf_filenm_noncomp_results IS 'Treasury Noncompetitive Results PDF filename.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.xml_filenm_announcemt IS 'Treasury Offering Announcement XML filename.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.xml_filenm_comp_results IS 'Treasury Auction Results XML filename.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.xml_filenm_noncomp_results IS 'Treasury Noncompetitive Results XML filename.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.accrued_int IS 'The amount of interest per the Accrued Interest Per Amount value, that will accrue prior to the issue date of the security. The investor pays the accrued interest at settlement.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.accrued_int_per_amount IS 'Face amount used for calculating the accrued interest and adjusted accrued interest of the security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.adj_accrued_int IS 'The amount of interest per the Accrued Interest Per Amount value, that will accrue prior to the issue date of the security adjusted for inflation. The investor pays the adjusted accrued interest at settlement. Only applies to Treasury Inflation Protected Securities (TIPS).';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.adj_currently_outstanding IS 'Amount of the security that has already been issued adjusted for inflation. Only applies to Treasury Inflation Protected Securities (TIPS).';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.adj_price IS 'Inflation-adjusted price calculated based on the Price Per Amount value. Only applies to Treasury Inflation Protected Securities (TIPS).';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.allotted_pct_hi_discnt_margin IS 'Percentage determined at auction to prorate the securities awarded at the high discount margin.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.allotted_high_pctage_decimals IS 'The number of decimals that will be used when allocating the awards at the high rate, yield, or discount margin.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.allotted_pctage_high_rate IS 'Percentage determined at auction to prorate the securities awarded at the high rate.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.allotted_pctage_high_yield IS 'Percentage determined at auction to prorate the securities awarded at the high yield.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.announcemtd_corpus_cusip IS 'The Separate Trading of Registered Interest and Principal of Securities (STRIPS) CUSIP assigned to the principal portion of the originally announced security. Only applicable if the auction results in an unscheduled reopening of a different CUSIP than what was originally announced.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.announcemtd_cusip IS 'The CUSIP of the originally announced security. Only applicable if the auction results in an unscheduled reopening of a different CUSIP than what was originally announced.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.announcemtd_orig_dated_date IS 'The dated date of the originally announced CUSIP. Only applicable if the auction results in an unscheduled reopening of a different CUSIP than what was originally announced.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.announcemtd_orig_issue_date IS 'The issue date of the originally announced CUSIP. Only applicable if the auction results in an unscheduled reopening of a different CUSIP than what was originally announced.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.announcemtd_reopening IS 'Indicates if the originally announced CUSIP was a reopening. Only applicable if the auction results in an unscheduled reopening of a different CUSIP than what was originally announced.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.announcemtd_security_desc IS 'The security description of the originally announced CUSIP. Only applicable if the auction results in an unscheduled reopening of a different CUSIP than what was originally announced.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.announcemtd_security_type IS 'The security type of the originally announced CUSIP. Only applicable if the auction results in an unscheduled reopening of a different CUSIP than what was originally announced.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.announcemt_date IS 'The date that the security''s auction details are announced to the public.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.comp_apprx_amt_remaining IS 'Approximate offering amount remaining for competitive bids.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.avg_discnt_margin IS 'Not applicable to single-price auctions. For multiple-priced and price-based Floating Rate Note (FRN) auctions, it''s the weighted average discount margin of accepted and awarded bids.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.avg_investment_rate IS 'Not applicable to single-price auctions. For multiple-price and price-based auctions, it''s the bill''s coupon equivalent weighted average yield based on the purchase price, discount, and a 365- or 366-day year. The average investment rate can be used to compare to nominal coupon average yields.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.avg_price IS 'Not applicable to single-price auctions. In a multiple-price and price-based auctions it''s the price associated with the weighted average price of accepted and awarded bids.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.avg_rate IS 'Not applicable to single-price auctions. For multiple-priced and price-based bill auctions, it''s the weighted average rate of accepted and awarded bids.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.avg_yield IS 'Not applicable to single-price auctions. For multiple-priced and price-based coupon auctions, it''s the weighted average yield of accepted and awarded bids.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.bid_to_cover_ratio IS 'The total par amount received divided by the total par amount awarded for the security. It excludes System Open Market Account (SOMA) amounts.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.callable IS 'Indicates if the security is subject to a call provision. When Treasury exercises its options to call a security it intervenes prior to the security''s original maturity date and redeems the security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.called_date IS 'The date that a security was called to maturity.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.cash_management_bill IS 'Special bills offered occasionally as Treasury borrowing needs warrant. Cash Management Bills may not be purchased by Treasury Retail investors.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.comp_bid_decimals IS 'The number decimal positions for bid rate, yield, or discount margins';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.comp_bid_expression IS 'Format for how bids are specified during submission (Rate, Yield, or Discount Margin)';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.comp_discnt_margin_bid_increm IS 'Competitive bids using a discount margin must be submitted in this increment.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.comp_rate_bid_increments IS 'Competitive bids using a rate must be submitted in this increment.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.comp_yield_bid_increments IS 'Competitive bids using a yield must be submitted in this increment.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.corpus_cusip IS '"The Separate Trading of Registered Interest and Principal of Securities (STRIPS) CUSIP assigned to the principal portion of the security. Only applies if Strippable = ""Y"""';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.cpi_base_reference_period IS 'Consumer Price Index base period from the Bureau of Labor Statistics.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.currently_outstanding IS 'The amount that has already been issued for this CUSIP.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.dated_date IS 'The date that the security begins accruing interest.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.dated_date_diff_issue_date IS 'Indicates if the dated date is different than the issue date. Used to determine if there will be accrued interest or adjusted accrued interest.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.dir_bid_comp_par_awarded IS 'The amount of non-primary dealer competitive bids awarded in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.dir_bid_comp_par_recog IS 'The amount of non-primary dealers competitive bids received in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.dir_bid_noncomp_par_awarded IS 'The amount of non-primary dealer noncompetitive bids awarded in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.dir_bid_noncomp_par_recog IS 'The amount of non-primary dealers noncompetitive bids received in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.direct_ppt_bids_accepted IS 'Indicates if competitive tenders are accepted into the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.direct_ppt_inside_amt IS 'Indicates whether bids from Direct Participants are included within or will be in addition to the offering amount';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.eligible_call_date IS 'Earliest date the security being announced can be called.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.fima_comp_bids_accepted IS 'Indicates whether competitive bids from Foreign and International Monetary Authority (FIMA) accounts bidding through the Federal Reserve Bank of New York are accepted.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.fima_included IS 'Indicates if Foreign and International Monetary Authority (FIMA) competitive bids are included in reaching the offering amount for the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.fima_noncomp_bids_accepted IS 'Indicates whether noncompetitive bids from Foreign and International Monetary Authority (FIMA) accounts bidding through the Federal Reserve Bank of New York are accepted.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.fima_noncomp_inside_amt IS 'Indicates if Foreign and International Monetary Authority (FIMA) noncompetitive bids are included in reaching the offering amount for the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.fima_noncomp_par_awarded IS 'The total amount of noncompetitive Foreign and International Monetary Authority (FIMA) bids awarded in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.fima_noncomp_par_recog IS 'The total amount of noncompetitive Foreign and International Monetary Authority (FIMA) bids recognized in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.first_int_payment_length IS 'Length of the first interest payment (Normal, Long, or Short).';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.floating_rate IS 'Indicates whether the security is a Floating Rate Note (FRN).';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.int_payment_frequency IS 'The frequency of the interest payments paid to the investor. Coupons have semi-annual interest payments. Floating rate notes have quarterly interest payments.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.grand_total_par_awarded IS 'The sum of all bids awarded for a specific security being auctioned.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.grand_total_par_recog IS 'The sum of all bids recognized for the security being auctioned.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.high_discnt_margin IS 'In single-price and multiple-price auctions, the highest discount margin accepted and awarded. In a price-based auction, it is the discount margin associated with the lowest price accepted.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.high_rate IS 'In single-price and multiple-price bill auctions, the highest rate accepted and awarded.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.high_yield IS 'In single-priced and multiple-price nominal coupon and TIPS auctions, the highest yield accepted and awarded.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.frn_index_determination_date IS 'The Floating Rate Note (FRN) index determination date.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.frn_index_determination_rate IS 'The rate used to determine the Floating Rate Note (FRN) index.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.announcemtd_index_ratio IS 'The index ratio on the announcement date. Only applies to Treasury Inflation Protected Securities (TIPS).';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.index_ratio_on_issue_date IS 'The index ratio on the issue date. Only applies to Treasury Inflation Protected Securities (TIPS).';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.indir_bid_comp_par_awarded IS 'The amount of indirect (customer) competitive bids awarded in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.indir_bid_comp_par_recog IS 'The amount of indirect (customer) competitive bids received in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.indir_bid_noncomp_par_awarded IS 'The amount of indirect (customer) noncompetitive bids awarded in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.indir_bid_noncomp_recog IS 'The amount of indirect (customer) noncompetitive bids received in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.indirct_ppt_bids_accepted IS 'Indicates whether indirect (customer) bids are accepted into the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.indirct_ppt_inside_amt IS 'Indicates whether indirect (customer) bids are included within or will be in addition to the offering amount.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.inflation_protected IS 'Indicates whether the security is a Treasury Inflation Protected Security (TIPS).';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.int_rate IS 'Coupon rate or annual percentage rate paid on face value of security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.investment_rate IS 'The bill''s coupon equivalent yield based on the purchase price, discount, and a 365- or 366-day year. The investment rate can be used to compare to nominal coupon yields that pays semi-annual interest.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.long_short_first_int_payment IS 'Face amount used for calculating a long or short first interest payment.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.long_short_first_int_pmt_amt IS 'Amount per face amount of a long or short first interest payment.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.low_discnt_margin IS 'Low discount margin at which the par awarded amount for competitive bids were at or below.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.low_discnt_margin_threshold IS 'Percentage used to determine the low discount margin.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.low_investment_rate IS 'Not applicable to single-price auctions. For a multi-price and price-based bill auction, the bill''s low coupon equivalent yield based on the purchase price, discount, and a 365- or 366-day year. The low investment rate can be used to compare to nominal coupon low yields that pays semi-annual interest.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.low_price IS 'Not applicable to single-price auctions. For multi-price and price-based auctions, price associated with the low rate, yield, or discount margin of the security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.low_rate IS 'Low rate at which the par awarded amount for competitive bids were at or below.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.low_rate_threshold IS 'Percentage used to determine the low rate.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.low_yield IS 'Low yield at which the par awarded amount for competitive bids were at or below.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.low_yield_threshold IS 'Percentage used to determine the low yield.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.maturing_date IS 'The maturity date of other securities of the same type that correspond to the issue date of the security being announced/auctioned.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.maturing_securities_type IS 'The type of securities (Bill or Coupon) maturing on the issue date of the security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.max_comp_award IS 'The maximum competitive amount that may be awarded to any single or related submitter/bidder.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.max_noncomp_award IS 'The maximum noncompetitive amount that may be awarded to any single or related submitter/bidder.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.max_single_bid IS 'The maximum bid amount at any single discount margin accepted into the competitive auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.max_recog_single_rate_bid IS 'The maximum bid amount at any single rate accepted into the competitive auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.max_recog_single_yield_bid IS 'The maximum bid amount at any single yield accepted into the competitive auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.med__discnt_margin IS 'Median discount margin at which the par awarded amount for competitive bids were at or below.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.med__discnt_margin_threshold IS 'Percentage used to determine the median discount margin.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.med_rate IS 'Median rate at which the par awarded amount for competitive bids were at or below.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.med_rate_threshold IS 'Percentage used to determine the median rate.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.med_yield IS 'Median yield at which the par awarded amount for competitive bids were at or below.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.med_yield_threshold IS 'Percentage used to determine the median yield.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.min_strip_amt IS '"The minimum amount that may be stripped under the Separate Trading of Registered Interest and Principal of Securities (STRIPS) program. Only applies if Strippable = ""Y"""';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.min_bid_amt IS 'The minimum bid amount accepted in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.min_to_issue_amt IS 'The minimum amount issued for the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.multiples_to_bid_amt IS 'Smallest bid increment for the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.multiples_to_issue_amt IS 'Smallest increment that may be issued for the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.nlp_exclusion_amt IS 'The amount of holdings that you may exclude from the net long position calculation.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.nlp_reporting_threshold IS 'The amount an investor may subtract when calculating their net long position (NLP).';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.noncomp_bids_accepted IS 'Indicated if noncompetitive bids are accepted.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.offering_amt IS 'The dollar amount offered for purchase of the security being announced.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.original_dated_date IS 'The date that the original issue of the security being announced began accruing interest.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.original_issue_date IS 'The date that the original issue of the security being announced was issued.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.original_security_term IS 'The security term of the original issue of the CUSIP.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.high_price IS 'The price of a security calculated based on the Price Per Amount value. Adjusted price for Treasury Inflation Protected Securities (TIPS).';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.pricing_method IS 'Single-Price - an auction in which all successful bidders pay the same price regardless of the yields, discount rates, or discount margins they each bid. Multiple-Price - an auction in which each bidder specifies the rate, yield or discount margin they are willing to pay. Successful competitive bidders pay the price equivalent to the rate, yield, or discount margin they bid Price-Based - an auction in which each bidder specifies the price they are willing to pay for the security. Successful competitive bidders are awarded securities at the price they bid at the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.prim_deal_bids_accepted IS 'Indicates whether bids from Primary Dealers are accepted.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.prim_deal_comp_par_awarded IS 'The dollar amount of primary dealer bids awarded in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.prim_deal_comp_par_recog IS 'Par recognized amount for Primary Dealers bidding competitively.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.prim_deal_inside IS 'Indicates whether bids from Primary Dealers are included within or will be in addition to the offering amount.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.prim_deal_noncomp_par_awarded IS 'Par awarded amount for Primary Dealers bidding noncompetitively.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.prim_deal_noncomp_recog IS 'Par recognized amount for Primary Dealers bidding noncompetitively.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.private_holdings IS 'Amount of privately held marketable securities that mature when the security being announced is issued.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.announcemtd_ref_cpi IS 'Reference Consumer Price Index (CPI) value on the announcement date of the security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.ref_cpi_on_issue_date IS 'Reference Consumer Price Index (CPI) value on the issue date of the security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.ref_cpi_on_orig_dated_date IS 'Reference Consumer Price Index (CPI) value on the original dated date of the security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.reopening IS 'Indicates whether the security is an auction of an additional amount of an outstanding security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.retail_noncomp_par_recog IS 'Par recognized amount for Treasury Retail investors bidding noncompetitively.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.security_term IS 'The term of the security expressed in weeks for bills and years/months for coupons.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.security_term_day IS 'Bill''s security term expressed in days.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.security_term_month IS 'Coupon''s security term expressed in months.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.security_term_week IS 'Bill''s security term expressed in weeks.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.security_term_year IS 'Coupon''s security term expressed in years.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.series IS 'Description used to identify securities by maturity date. The series consist of one or two letters and the year the security being announced matures.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.soma_bids_accepted IS 'Indicates whether System Open Market Account (SOMA) bids are accepted in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.soma_holdings IS 'System Open Market Account (SOMA) holdings that mature on the issue date of the security being announced.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.soma_inside_amt IS 'Indicates if System Open Market Account (SOMA) bids are included in reaching the offering amount for the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.soma_noncomp_par_awarded IS 'The amount of System Open Market Account (SOMA) bids awarded in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.soma_noncomp_par_recog IS 'The amount System Open Market Account (SOMA) bids recognized in the auction.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.spread IS 'Fixed amount over the life of a Floating Rate Note (FRN) that is added to the index rate in order to determine the interest rate of the security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.std_int_payment IS 'The semi-annual interest payment amount per the Standard Interest Payment Per Amount par value.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.std_int_payment_per_amt IS 'The per par amount used to calculate the standard interest payment for the security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.strippable IS 'Indicates if the interest payments and principle of the security can be separated under the Separate Trading of Registered Interest and Principal of Securities (STRIPS) program.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.subtot_comp_inside_awrd IS 'Subtotal par awarded amount for all participants considered inside of offering amount who bid competitively.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.subtot_comp_outside_awrd IS 'Subtotal par awarded amount for all participants considered outside of offering amount who bid competitively.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.subtot_comp_inside_recog IS 'Subtotal par recognized amount for all participants considered inside of offering amount who bid competitively.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.subtot_comp_outside_recog IS 'Subtotal par recognized amount for all participants considered outside of offering amount who bid competitively.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.subtot_noncomp_inside_awrd IS 'Subtotal par awarded amount for all participants considered inside of offering amount who bid noncompetitively.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.subtot_noncomp_outside_awrd IS 'Subtotal par awarded amount for all participants considered outside of offering amount who bid noncompetitively.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.subtot_noncomp_inside_recog IS 'Subtotal par recognized amount for all participants considered inside of offering amount who bid noncompetitively.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.subtot_noncomp_outside_recog IS 'Subtotal par recognized amount for all participants considered outside of offering amount who bid noncompetitively.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.technique IS 'Technique used for the sale of the security.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.t_dir_bid_noncomp_recog IS 'Tentative par recognized amount for Direct Bidders bidding noncompetitively, final results may differ slightly after the release of the official auction results for various operational reasons';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.t_fima_noncomp_par_recog IS 'Tentative par recognized amount for Foreign International Monetary Authority (FIMA) bidding noncompetitively, final results may differ slightly after the release of the official auction results for various operational reasons';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.t_indir_bid_noncomp_recog IS 'Tentative par recognized amount for Indirect Bidders bidding noncompetitively, final results may differ slightly after the release of the official auction results for various operational reasons.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.t_prim_dealer_noncomp_recog IS 'Tentative par recognized amount for Primary Dealers bidding noncompetitively, final results may differ slightly after the release of the official auction results for various operational reasons.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.t_retail_noncomp_par_recog IS 'Tentative par recognized amount for Retail investors bidding noncompetitively, final results may differ slightly after the release of the official auction results for various operational reasons';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.t_soma_noncomp_par_recog IS 'Tentative par recognized amount for SOMA bidding noncompetitively, final results may differ slightly after the release of the official auction results for various operational reasons.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.tsubtot_noncomp_inside_recog IS 'Tentative subtotal of noncompetitive par recognized amount for participants bidding noncompetitively inside of the offering amount, final results may differ slightly after the release of the official auction results for various operational reasons';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.tsubtot_noncomp_outside_recog IS 'Tentative subtotal of noncompetitive par recognized amount for participants bidding noncompetitively outside of the offering amount, final results may differ slightly after the release of the official auction results for various operational reasons';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.tiin_conversion_factor IS 'The factor that makes all interest payments stripped from this TIPS fungible.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.tiin_convers_factor_per_amt IS 'Face amount used for the TIIN Conversion Factor.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.total_mkt_amt_outstanding IS 'Amount of total marketable securities that mature when the security being announced is issued.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.total_par_inside_awarded IS 'Total par awarded amount for all participants considered inside of offering amount.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.total_par_outside_awarded IS 'Total par awarded amount for all participants considered outside of offering amount.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.total_par_inside_recog IS 'Total par recognized amount for all participants considered inside of offering amount.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.total_par_outside_recog IS 'Total par recognized amount for all participants considered outside of offering amount.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.retail_bids_accepted IS 'Indicates if a security is available for purchase by Treasury Retail bidders.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.retail_inside_amt IS 'Indicates whether bids from Treasury retail investors are included within or will be in addition to the offering amount.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.unadj_accrued_int IS 'The amount of accrued interest per the AccruedInterestPerAmount value for Treasury Inflation-Protected Securities (TIPS) before it is adjusted for inflation.';

COMMENT ON COLUMN treasury.treasury_securities_auctions_v2.unadj_price IS 'Price of Treasury Inflation-Protected Securities (TIPS) calculated based on the Price Per Amount value without adjusting for inflation.';

CREATE TABLE IF NOT EXISTS treasury.tror (
	record_date DATE,
	agency_name TEXT,
	agency_code TEXT,
	receivable_type_description TEXT,
	receivable_type_id TEXT,
	funding_type_description TEXT,
	funding_type_id TEXT,
	beginning_fiscal_year_amt NUMERIC,
	beginning_fiscal_year_cnt NUMERIC,
	new_receivables_amt NUMERIC,
	new_receivables_cnt NUMERIC,
	accruals_amt NUMERIC,
	collections_total_amt NUMERIC,
	collections_agency_amt NUMERIC,
	collections_third_amt NUMERIC,
	collections_asset_amt NUMERIC,
	collections_top_cs_amt NUMERIC,
	collections_sale_foreclose_amt NUMERIC,
	collections_doj_amt NUMERIC,
	collections_other_amt NUMERIC,
	adjustments_total_amt NUMERIC,
	adjustments_total_cnt NUMERIC,
	adjustments_reclassified_amt NUMERIC,
	adjustments_asset_sales_amt NUMERIC,
	adjustments_consolidations_amt NUMERIC,
	adjustments_foreclosure_amt NUMERIC,
	adjustments_resinstated_amt NUMERIC,
	written_off_total_amt NUMERIC,
	written_off_total_cnt NUMERIC,
	currently_not_collectible_amt NUMERIC,
	currently_not_collectible_cnt NUMERIC,
	written_off_closed_out_amt NUMERIC,
	written_off_closed_out_cnt NUMERIC,
	end_bal_amt NUMERIC,
	end_bal_cnt NUMERIC,
	end_foreign_sovereign_amt NUMERIC,
	end_foreign_sovereign_cnt NUMERIC,
	end_state_local_amt NUMERIC,
	end_state_local_cnt NUMERIC,
	end_rescheduled_ddebt_amt NUMERIC,
	end_rescheduled_ddebt_cnt NUMERIC,
	end_rescheduled_non_ddebt_amt NUMERIC,
	end_rescheduled_non_ddebt_cnt NUMERIC,
	end_interest_late_charge_amt NUMERIC,
	end_a129_exclusions_amt NUMERIC,
	end_a129_exclusions_cnt NUMERIC,
	ddebt_1_to_30_days_amt NUMERIC,
	ddebt_1_to_30_days_cnt NUMERIC,
	ddebt_31_to_60_days_amt NUMERIC,
	ddebt_31_to_60_days_cnt NUMERIC,
	ddebt_61_to_90_days_amt NUMERIC,
	ddebt_61_to_90_days_cnt NUMERIC,
	ddebt_91_to_120_days_amt NUMERIC,
	ddebt_91_to_120_days_cnt NUMERIC,
	ddebt_121_to_150_days_amt NUMERIC,
	ddebt_121_to_150_days_cnt NUMERIC,
	ddebt_151_to_180_days_amt NUMERIC,
	ddebt_151_to_180_days_cnt NUMERIC,
	ddebt_181_to_365_days_amt NUMERIC,
	ddebt_181_to_365_days_cnt NUMERIC,
	ddebt_1_to_2_yrs_amt NUMERIC,
	ddebt_1_to_2_yrs_cnt NUMERIC,
	ddebt_2_to_6_yrs_amt NUMERIC,
	ddebt_2_to_6_yrs_cnt NUMERIC,
	ddebt_6_to_10_yrs_amt NUMERIC,
	ddebt_6_to_10_yrs_cnt NUMERIC,
	ddebt_over_10_yrs_amt NUMERIC,
	ddebt_over_10_yrs_cnt NUMERIC,
	ddebt_by_age_total_amt NUMERIC,
	ddebt_by_age_total_cnt NUMERIC,
	ddebt_commercial_amt NUMERIC,
	ddebt_commercial_cnt NUMERIC,
	ddebt_consumer_amt NUMERIC,
	ddebt_consumer_cnt NUMERIC,
	ddebt_foreign_sovereign_amt NUMERIC,
	ddebt_foreign_sovereign_cnt NUMERIC,
	ddebt_state_local_amt NUMERIC,
	ddebt_state_local_cnt NUMERIC,
	ddebt_by_category_total_amt NUMERIC,
	ddebt_by_category_total_cnt NUMERIC,
	credit_bureau_commercial_amt NUMERIC,
	credit_bureau_commercial_cnt NUMERIC,
	credit_bureau_consumer_amt NUMERIC,
	credit_bureau_consumer_cnt NUMERIC,
	credit_bureau_total_amt NUMERIC,
	credit_bureau_total_cnt NUMERIC,
	ddebt_1_120_bankruptcy_amt NUMERIC,
	ddebt_1_120_bankruptcy_cnt NUMERIC,
	ddebt_1_120_forbear_appeal_amt NUMERIC,
	ddebt_1_120_forbear_appeal_cnt NUMERIC,
	ddebt_1_120_foreclosure_amt NUMERIC,
	ddebt_1_120_foreclosure_cnt NUMERIC,
	ddebt_1_120_prv_cltn_agcy_amt NUMERIC,
	ddebt_1_120_prv_cltn_agcy_cnt NUMERIC,
	ddebt_1_120_litigation_amt NUMERIC,
	ddebt_1_120_litigation_cnt NUMERIC,
	ddebt_1_120_intern_offset_amt NUMERIC,
	ddebt_1_120_intern_offset_cnt NUMERIC,
	ddebt_1_120_wage_garnish_amt NUMERIC,
	ddebt_1_120_wage_garnish_cnt NUMERIC,
	ddebt_1_120_treas_cs_amt NUMERIC,
	ddebt_1_120_treas_cs_cnt NUMERIC,
	ddebt_1_120_treas_offset_amt NUMERIC,
	ddebt_1_120_treas_offset_cnt NUMERIC,
	ddebt_1_120_agency_amt NUMERIC,
	ddebt_1_120_agency_cnt NUMERIC,
	ddebt_1_120_other_amt NUMERIC,
	ddebt_1_120_other_cnt NUMERIC,
	ddebt_1_120_total_amt NUMERIC,
	ddebt_1_120_total_cnt NUMERIC,
	top_elig_ddebt_over_120_amt NUMERIC,
	top_elig_ddebt_over_120_cnt NUMERIC,
	top_elig_cnc_amt NUMERIC,
	top_elig_cnc_cnt NUMERIC,
	top_elig_120_cnc_total_amt NUMERIC,
	top_elig_120_cnc_total_cnt NUMERIC,
	top_inelig_bankruptcy_amt NUMERIC,
	top_inelig_bankruptcy_cnt NUMERIC,
	top_inelig_forbear_appeal_amt NUMERIC,
	top_inelig_forbear_appeal_cnt NUMERIC,
	top_inelig_foreclosure_amt NUMERIC,
	top_inelig_foreclosure_cnt NUMERIC,
	top_inelig_other_amt NUMERIC,
	top_inelig_other_cnt NUMERIC,
	top_elig_total_amt NUMERIC,
	top_elig_total_cnt NUMERIC,
	top_expt_foreign_sovereign_amt NUMERIC,
	top_expt_foreign_sovereign_cnt NUMERIC,
	top_expt_state_local_amt NUMERIC,
	top_expt_state_local_cnt NUMERIC,
	top_expt_other_amt NUMERIC,
	top_expt_other_cnt NUMERIC,
	top_expt_agency_req_ref_amt NUMERIC,
	top_expt_agency_req_ref_cnt NUMERIC,
	top_expt_agency_direct_ref_amt NUMERIC,
	top_expt_agency_direct_ref_cnt NUMERIC,
	top_expt_cs_ref_amt NUMERIC,
	top_expt_cs_ref_cnt NUMERIC,
	top_referred_total_amt NUMERIC,
	top_referred_total_cnt NUMERIC,
	cs_elig_ddebt_over_180_amt NUMERIC,
	cs_elig_ddebt_over_180_cnt NUMERIC,
	cs_elig_cnc_amt NUMERIC,
	cs_elig_cnc_cnt NUMERIC,
	cs_elig_180_cnc_total_amt NUMERIC,
	cs_elig_180_cnc_total_cnt NUMERIC,
	cs_inelig_bankruptcy_amt NUMERIC,
	cs_inelig_bankruptcy_cnt NUMERIC,
	cs_inelig_forbear_appeal_amt NUMERIC,
	cs_inelig_forbear_appeal_cnt NUMERIC,
	cs_inelig_foreclosure_amt NUMERIC,
	cs_inelig_foreclosure_cnt NUMERIC,
	cs_inelig_other_amt NUMERIC,
	cs_inelig_other_cnt NUMERIC,
	cs_elig_total_amt NUMERIC,
	cs_elig_total_cnt NUMERIC,
	cs_expt_foreign_sovereign_amt NUMERIC,
	cs_expt_foreign_sovereign_cnt NUMERIC,
	cs_expt_litigation_amt NUMERIC,
	cs_expt_litigation_cnt NUMERIC,
	cs_expt_prv_cltn_agcy_amt NUMERIC,
	cs_expt_prv_cltn_agcy_cnt NUMERIC,
	cs_expt_internal_offset_amt NUMERIC,
	cs_expt_internal_offset_cnt NUMERIC,
	cs_expt_exempt_treasury_amt NUMERIC,
	cs_expt_exempt_treasury_cnt NUMERIC,
	cs_expt_returned_amt NUMERIC,
	cs_expt_returned_cnt NUMERIC,
	cs_expt_other_amt NUMERIC,
	cs_expt_other_cnt NUMERIC,
	cs_expt_req_ref_amt NUMERIC,
	cs_expt_req_ref_cnt NUMERIC,
	cs_expt_ref_amt NUMERIC,
	cs_expt_ref_cnt NUMERIC,
	cs_referred_total_amt NUMERIC,
	cs_referred_total_cnt NUMERIC,
	collected_ddebt_pca_amt NUMERIC,
	collected_ddebt_pca_cnt NUMERIC,
	collected_ddebt_litigation_amt NUMERIC,
	collected_ddebt_litigation_cnt NUMERIC,
	collected_ddebt_internal_amt NUMERIC,
	collected_ddebt_internal_cnt NUMERIC,
	collected_ddebt_third_amt NUMERIC,
	collected_ddebt_third_cnt NUMERIC,
	collected_ddebt_asset_amt NUMERIC,
	collected_ddebt_asset_cnt NUMERIC,
	collected_ddebt_wage_amt NUMERIC,
	collected_ddebt_wage_cnt NUMERIC,
	collected_ddebt_cs_amt NUMERIC,
	collected_ddebt_cs_cnt NUMERIC,
	collected_ddebt_top_amt NUMERIC,
	collected_ddebt_top_cnt NUMERIC,
	collected_ddebt_agency_amt NUMERIC,
	collected_ddebt_agency_cnt NUMERIC,
	collected_ddebt_other_amt NUMERIC,
	collected_ddebt_other_cnt NUMERIC,
	collected_ddebt_total_amt NUMERIC,
	collected_ddebt_total_cnt NUMERIC,
	cnc_prv_cltn_agcy_amt NUMERIC,
	cnc_prv_cltn_agcy_cnt NUMERIC,
	cnc_treas_cs_amt NUMERIC,
	cnc_treas_cs_cnt NUMERIC,
	cnc_treas_top_amt NUMERIC,
	cnc_treas_top_cnt NUMERIC,
	cnc_other_amt NUMERIC,
	cnc_other_cnt NUMERIC,
	cnc_total_amt NUMERIC,
	cnc_total_cnt NUMERIC,
	cnc_closed_out_current_fy_amt NUMERIC,
	cnc_closed_out_current_fy_cnt NUMERIC,
	closed_out_previous_cal_yr_amt NUMERIC,
	closed_out_previous_cal_yr_cnt NUMERIC,
	reported_irs_1099c_amt NUMERIC,
	reported_irs_1099c_cnt NUMERIC,
	not_required_irs_1099c_amt NUMERIC,
	not_required_irs_1099c_cnt NUMERIC,
	not_reported_irs_1099c_amt NUMERIC,
	not_reported_irs_1099c_cnt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.tror IS 'Treasury Report on Receivables Full Data. A row displays the amount and/or count of debt collected and owed, as well as delinquent debt collected, owed, and written off for the agency and type of receivable in the reporting quarter.';

COMMENT ON COLUMN treasury.tror.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.tror.agency_name IS 'The agency name associated with the agency code for which the receivables apply.';

COMMENT ON COLUMN treasury.tror.agency_code IS 'The code assigned to the specific agency for which the receivables apply.';

COMMENT ON COLUMN treasury.tror.receivable_type_description IS 'Receivable Type of the row. The three types are Direct Loans, Defaulted Guaranteed Loans and Administrative Receivables.';

COMMENT ON COLUMN treasury.tror.receivable_type_id IS 'Receivable Type of the row. The three types are identified by the following letters: D (Direct Loans), F (Defaulted Guaranteed Loans), A (Administrative Receivables).';

COMMENT ON COLUMN treasury.tror.funding_type_description IS 'Funding Type of the row. The two types are Chief Financial Officer (CFO) and Non-CFO.';

COMMENT ON COLUMN treasury.tror.funding_type_id IS 'Funding Type of the row. The two types are identified by the following numbers: 02 (Non-CFO), 03 (CFO).';

COMMENT ON COLUMN treasury.tror.beginning_fiscal_year_amt IS 'Total amount of outstanding receivables owed at the beginning of the fiscal year.';

COMMENT ON COLUMN treasury.tror.beginning_fiscal_year_cnt IS 'Total count of outstanding receivables owed at the beginning of the fiscal year.';

COMMENT ON COLUMN treasury.tror.new_receivables_amt IS 'Total amount of new receivables.';

COMMENT ON COLUMN treasury.tror.new_receivables_cnt IS 'Total count of new receivables.';

COMMENT ON COLUMN treasury.tror.accruals_amt IS 'Total amount of accruals.';

COMMENT ON COLUMN treasury.tror.collections_total_amt IS 'Total amount of collections on receivables.';

COMMENT ON COLUMN treasury.tror.collections_agency_amt IS 'Amount of collections on receivables by agencies.';

COMMENT ON COLUMN treasury.tror.collections_third_amt IS 'Amount of collections on receivables by third parties.';

COMMENT ON COLUMN treasury.tror.collections_asset_amt IS 'Amount of collections on receivables by asset sales.';

COMMENT ON COLUMN treasury.tror.collections_top_cs_amt IS 'Amount of collections on receivables by the Treasury Offset Program (TOP) and Cross-Servicing (CS) Program.';

COMMENT ON COLUMN treasury.tror.collections_sale_foreclose_amt IS 'Amount of collections on receivables by sales after foreclosure.';

COMMENT ON COLUMN treasury.tror.collections_doj_amt IS 'Amount of collections on receivables by Department of Justice litigation.';

COMMENT ON COLUMN treasury.tror.collections_other_amt IS 'Amount of collections on receivables by other activity.';

COMMENT ON COLUMN treasury.tror.adjustments_total_amt IS 'Total amount of adjustments to receivables including reclassified/adjusted amounts, adjustments due to sale of assets, consolidations, foreclosure adjustments, and written off debts reinstated for collection.';

COMMENT ON COLUMN treasury.tror.adjustments_total_cnt IS 'Total count of adjustments to receivables.';

COMMENT ON COLUMN treasury.tror.adjustments_reclassified_amt IS 'Amount of adjustments due to reclassifications.';

COMMENT ON COLUMN treasury.tror.adjustments_asset_sales_amt IS 'Amount of adjustments due to sale of assets.';

COMMENT ON COLUMN treasury.tror.adjustments_consolidations_amt IS 'Amount of adjustments due to consolidations.';

COMMENT ON COLUMN treasury.tror.adjustments_foreclosure_amt IS 'Amount of adjustments due to foreclosure.';

COMMENT ON COLUMN treasury.tror.adjustments_resinstated_amt IS 'Amount of adjustments due to written off debts being reinstated for collection.';

COMMENT ON COLUMN treasury.tror.written_off_total_amt IS 'Total amount of receivables written off.';

COMMENT ON COLUMN treasury.tror.written_off_total_cnt IS 'Total count of receivables written off.';

COMMENT ON COLUMN treasury.tror.currently_not_collectible_amt IS 'Amount of receivables currently not collectible (written off but not closed out).';

COMMENT ON COLUMN treasury.tror.currently_not_collectible_cnt IS 'Count of receivables currently not collectible (written off but not closed out).';

COMMENT ON COLUMN treasury.tror.written_off_closed_out_amt IS 'Amount of receivables written off and closed out.';

COMMENT ON COLUMN treasury.tror.written_off_closed_out_cnt IS 'Count of receivables written off and closed out.';

COMMENT ON COLUMN treasury.tror.end_bal_amt IS 'Total amount of outstanding receivables owed at the end of the fiscal quarter. The total outstanding receivable balance at the end of a fiscal quarter is the net of receivables that remained unpaid from previous fiscal quarters and new receivables recorded during that fiscal quarter, less collections, adjustments, and amounts written off and closed out.';

COMMENT ON COLUMN treasury.tror.end_bal_cnt IS 'Total count of outstanding receivables owed at the end of the fiscal quarter. The total outstanding receivable balance at the end of a fiscal quarter is the net of receivables that remained unpaid from previous fiscal quarters and new receivables recorded during that fiscal quarter, less collections, adjustments, and amounts written off and closed out.';

COMMENT ON COLUMN treasury.tror.end_foreign_sovereign_amt IS 'Amount of end balance attributed to foreign and sovereign government.';

COMMENT ON COLUMN treasury.tror.end_foreign_sovereign_cnt IS 'Count of end balance attributed to foreign and sovereign government.';

COMMENT ON COLUMN treasury.tror.end_state_local_amt IS 'Amount of end balance attributed to state and local government.';

COMMENT ON COLUMN treasury.tror.end_state_local_cnt IS 'Count of end balance attributed to state and local government.';

COMMENT ON COLUMN treasury.tror.end_rescheduled_ddebt_amt IS 'Amount of end balance attributed to rescheduled delinquent debt.';

COMMENT ON COLUMN treasury.tror.end_rescheduled_ddebt_cnt IS 'Count of end balance attributed to rescheduled delinquent debt.';

COMMENT ON COLUMN treasury.tror.end_rescheduled_non_ddebt_amt IS 'Amount of end balance attributed to rescheduled non-delinquent debt.';

COMMENT ON COLUMN treasury.tror.end_rescheduled_non_ddebt_cnt IS 'Count of end balance attributed to rescheduled non-delinquent debt.';

COMMENT ON COLUMN treasury.tror.end_interest_late_charge_amt IS 'Amount of end balance attributed to interest and late charges.';

COMMENT ON COLUMN treasury.tror.end_a129_exclusions_amt IS 'Amount of end balance currently not collectible with an A-129 justification.';

COMMENT ON COLUMN treasury.tror.end_a129_exclusions_cnt IS 'Count of end balance currently not collectible with an A-129 justification.';

COMMENT ON COLUMN treasury.tror.ddebt_1_to_30_days_amt IS 'Amount of delinquent debt between 1 and 30 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_1_to_30_days_cnt IS 'Count of delinquent debt between 1 and 30 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_31_to_60_days_amt IS 'Amount of delinquent debt between 31 and 60 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_31_to_60_days_cnt IS 'Count of delinquent debt between 31 and 60 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_61_to_90_days_amt IS 'Amount of delinquent debt between 61 and 90 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_61_to_90_days_cnt IS 'Count of delinquent debt between 61 and 90 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_91_to_120_days_amt IS 'Amount of delinquent debt between 91 and 120 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_91_to_120_days_cnt IS 'Count of delinquent debt between 91 and 120 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_121_to_150_days_amt IS 'Amount of delinquent debt between 121 and 150 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_121_to_150_days_cnt IS 'Count of delinquent debt between 121 and 150 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_151_to_180_days_amt IS 'Amount of delinquent debt between 151 and 180 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_151_to_180_days_cnt IS 'Count of delinquent debt between 151 and 180 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_181_to_365_days_amt IS 'Amount of delinquent debt between 181 and 365 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_181_to_365_days_cnt IS 'Count of delinquent debt between 181 and 365 days old.';

COMMENT ON COLUMN treasury.tror.ddebt_1_to_2_yrs_amt IS 'Amount of delinquent debt between 1 and 2 years old.';

COMMENT ON COLUMN treasury.tror.ddebt_1_to_2_yrs_cnt IS 'Count of delinquent debt between 1 and 2 years old.';

COMMENT ON COLUMN treasury.tror.ddebt_2_to_6_yrs_amt IS 'Amount of delinquent debt between 2 and 6 years old.';

COMMENT ON COLUMN treasury.tror.ddebt_2_to_6_yrs_cnt IS 'Count of delinquent debt between 2 and 6 years old.';

COMMENT ON COLUMN treasury.tror.ddebt_6_to_10_yrs_amt IS 'Amount of delinquent debt between 6 and 10 years old.';

COMMENT ON COLUMN treasury.tror.ddebt_6_to_10_yrs_cnt IS 'Count of delinquent debt between 6 and 10 years old.';

COMMENT ON COLUMN treasury.tror.ddebt_over_10_yrs_amt IS 'Amount of delinquent debt over 10 years old.';

COMMENT ON COLUMN treasury.tror.ddebt_over_10_yrs_cnt IS 'Count of delinquent debt over 10 years old.';

COMMENT ON COLUMN treasury.tror.ddebt_by_age_total_amt IS 'Total amount of delinquent debt of all ages.';

COMMENT ON COLUMN treasury.tror.ddebt_by_age_total_cnt IS 'Total count of delinquent debt of all ages.';

COMMENT ON COLUMN treasury.tror.ddebt_commercial_amt IS 'Amount of commercial delinquent debt.';

COMMENT ON COLUMN treasury.tror.ddebt_commercial_cnt IS 'Count of commercial delinquent debt.';

COMMENT ON COLUMN treasury.tror.ddebt_consumer_amt IS 'Amount of consumer delinquent debt.';

COMMENT ON COLUMN treasury.tror.ddebt_consumer_cnt IS 'Count of consumer delinquent debt.';

COMMENT ON COLUMN treasury.tror.ddebt_foreign_sovereign_amt IS 'Amount of foreign and sovereign government delinquent debt.';

COMMENT ON COLUMN treasury.tror.ddebt_foreign_sovereign_cnt IS 'Count of foreign and sovereign government delinquent debt.';

COMMENT ON COLUMN treasury.tror.ddebt_state_local_amt IS 'Amount of state and local government delinquent debt.';

COMMENT ON COLUMN treasury.tror.ddebt_state_local_cnt IS 'Count of state and local government delinquent debt.';

COMMENT ON COLUMN treasury.tror.ddebt_by_category_total_amt IS 'Total amount of delinquent debt of all categories.';

COMMENT ON COLUMN treasury.tror.ddebt_by_category_total_cnt IS 'Total count of delinquent debt of all categories.';

COMMENT ON COLUMN treasury.tror.credit_bureau_commercial_amt IS 'Amount of credit bureau reporting commercial debt.';

COMMENT ON COLUMN treasury.tror.credit_bureau_commercial_cnt IS 'Count of credit bureau reporting commercial debt.';

COMMENT ON COLUMN treasury.tror.credit_bureau_consumer_amt IS 'Amount of credit bureau reporting consumer debt.';

COMMENT ON COLUMN treasury.tror.credit_bureau_consumer_cnt IS 'Count of credit bureau reporting consumer debt.';

COMMENT ON COLUMN treasury.tror.credit_bureau_total_amt IS 'Total amount of credit bureau reporting debt.';

COMMENT ON COLUMN treasury.tror.credit_bureau_total_cnt IS 'Total count of credit bureau reporting debt.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_bankruptcy_amt IS 'Amount of debt less than 120 days delinquent in bankruptcy.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_bankruptcy_cnt IS 'Count of debt less than 120 days delinquent in bankruptcy.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_forbear_appeal_amt IS 'Amount of debt less than 120 days delinquent in forbearance or in the formal appeals process.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_forbear_appeal_cnt IS 'Count of debt less than 120 days delinquent in forbearance or in the formal appeals process.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_foreclosure_amt IS 'Amount of debt less than 120 days delinquent in foreclosure.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_foreclosure_cnt IS 'Count of debt less than 120 days delinquent in foreclosure.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_prv_cltn_agcy_amt IS 'Amount of debt less than 120 days delinquent at private collection agencies.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_prv_cltn_agcy_cnt IS 'Count of debt less than 120 days delinquent at private collection agencies.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_litigation_amt IS 'Amount of debt less than 120 days delinquent in litigation at the Department of Justice (DOJ) or Agency Counsel.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_litigation_cnt IS 'Count of debt less than 120 days delinquent in litigation at the Department of Justice (DOJ) or Agency Counsel.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_intern_offset_amt IS 'Amount of debt less than 120 days delinquent in the internal offset process.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_intern_offset_cnt IS 'Count of debt less than 120 days delinquent in the internal offset process.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_wage_garnish_amt IS 'Amount of debt less than 120 days delinquent in wage garnishment.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_wage_garnish_cnt IS 'Count of debt less than 120 days delinquent in wage garnishment.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_treas_cs_amt IS 'Amount of debt less than 120 days delinquent at Treasury for Cross-Servicing (CS).';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_treas_cs_cnt IS 'Count of debt less than 120 days delinquent at Treasury for Cross-Servicing (CS).';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_treas_offset_amt IS 'Amount of debt less than 120 days delinquent in Treasury for offset.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_treas_offset_cnt IS 'Count of debt less than 120 days delinquent in Treasury for offset.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_agency_amt IS 'Amount of debt less than 120 days delinquent at agency.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_agency_cnt IS 'Count of debt less than 120 days delinquent at agency.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_other_amt IS 'Amount of other debt less than 120 days delinquent.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_other_cnt IS 'Count of other debt less than 120 days delinquent.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_total_amt IS 'Total amount of debt less than 120 days delinquent.';

COMMENT ON COLUMN treasury.tror.ddebt_1_120_total_cnt IS 'Total count of debt less than 120 days delinquent.';

COMMENT ON COLUMN treasury.tror.top_elig_ddebt_over_120_amt IS 'Amount of debt eligible for Treasury Offset Program (TOP) over 120 days delinquent.';

COMMENT ON COLUMN treasury.tror.top_elig_ddebt_over_120_cnt IS 'Count of debt eligible for TOP over 120 days delinquent.';

COMMENT ON COLUMN treasury.tror.top_elig_cnc_amt IS 'Amount of debt eligible for TOP that is currently not collectible.';

COMMENT ON COLUMN treasury.tror.top_elig_cnc_cnt IS 'Count of debt eligible for TOP that is currently not collectible.';

COMMENT ON COLUMN treasury.tror.top_elig_120_cnc_total_amt IS 'Total amount of debt eligible for TOP over 120 days delinquent and/or currently not collectible.';

COMMENT ON COLUMN treasury.tror.top_elig_120_cnc_total_cnt IS 'Total count of debt eligible for TOP over 120 days delinquent and/or currently not collectible.';

COMMENT ON COLUMN treasury.tror.top_inelig_bankruptcy_amt IS 'Amount of debt ineligible for TOP in bankruptcy.';

COMMENT ON COLUMN treasury.tror.top_inelig_bankruptcy_cnt IS 'Count of debt ineligible for TOP in bankruptcy.';

COMMENT ON COLUMN treasury.tror.top_inelig_forbear_appeal_amt IS 'Amount of debt ineligible for TOP in forbearance or formal appeals process, including litigation.';

COMMENT ON COLUMN treasury.tror.top_inelig_forbear_appeal_cnt IS 'Count of debt ineligible for TOP in forbearance or formal appeals process, including litigation.';

COMMENT ON COLUMN treasury.tror.top_inelig_foreclosure_amt IS 'Amount of debt ineligible for TOP in foreclosure.';

COMMENT ON COLUMN treasury.tror.top_inelig_foreclosure_cnt IS 'Count of debt ineligible for TOP in foreclosure.';

COMMENT ON COLUMN treasury.tror.top_inelig_other_amt IS 'Amount of other debt ineligible for TOP.';

COMMENT ON COLUMN treasury.tror.top_inelig_other_cnt IS 'Count of other debt ineligible for TOP.';

COMMENT ON COLUMN treasury.tror.top_elig_total_amt IS 'Total balance amount of debt eligible for referral to TOP.';

COMMENT ON COLUMN treasury.tror.top_elig_total_cnt IS 'Total balance count of debt elidable for referral to TOP.';

COMMENT ON COLUMN treasury.tror.top_expt_foreign_sovereign_amt IS 'Amount of foreign and sovereign government debt excepted from referral to TOP.';

COMMENT ON COLUMN treasury.tror.top_expt_foreign_sovereign_cnt IS 'Count of foreign and sovereign government debt excepted from referral to TOP.';

COMMENT ON COLUMN treasury.tror.top_expt_state_local_amt IS 'Amount of debt in litigation for enforced collection debt excepted from referral to TOP.';

COMMENT ON COLUMN treasury.tror.top_expt_state_local_cnt IS 'Count of debt in litigation for enforced collection debt excepted from referral to TOP.';

COMMENT ON COLUMN treasury.tror.top_expt_other_amt IS 'Amount of other debt excepted from referral to TOP.';

COMMENT ON COLUMN treasury.tror.top_expt_other_cnt IS 'Count of other debt excepted from referral to TOP.';

COMMENT ON COLUMN treasury.tror.top_expt_agency_req_ref_amt IS 'Amount of debt required to be referred to TOP by agency.';

COMMENT ON COLUMN treasury.tror.top_expt_agency_req_ref_cnt IS 'Count of debt required to be referred to TOP by agency.';

COMMENT ON COLUMN treasury.tror.top_expt_agency_direct_ref_amt IS 'Amount of debt referred directly to TOP by agency.';

COMMENT ON COLUMN treasury.tror.top_expt_agency_direct_ref_cnt IS 'Count of debt referred directly to TOP by agency.';

COMMENT ON COLUMN treasury.tror.top_expt_cs_ref_amt IS 'Amount of debt referred to TOP through Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.top_expt_cs_ref_cnt IS 'Count of debt referred to TOP through Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.top_referred_total_amt IS 'Total balance amount of debt to be referred to TOP.';

COMMENT ON COLUMN treasury.tror.top_referred_total_cnt IS 'Total balance count of debt to be referred to TOP.';

COMMENT ON COLUMN treasury.tror.cs_elig_ddebt_over_180_amt IS 'Amount of debt eligible for Cross-Servicing (CS) over 180 days delinquent.';

COMMENT ON COLUMN treasury.tror.cs_elig_ddebt_over_180_cnt IS 'Count of debt eligible for Cross-Servicing (CS) over 180 days delinquent.';

COMMENT ON COLUMN treasury.tror.cs_elig_cnc_amt IS 'Amount of debt eligible for Cross-Servicing currently not collectible.';

COMMENT ON COLUMN treasury.tror.cs_elig_cnc_cnt IS 'Count of debt eligible for Cross-Servicing currently not collectible.';

COMMENT ON COLUMN treasury.tror.cs_elig_180_cnc_total_amt IS 'Total amount of debt eligible for Cross-Servicing over 180 days delinquent and/or currently not collectible.';

COMMENT ON COLUMN treasury.tror.cs_elig_180_cnc_total_cnt IS 'Total count of debt eligible for Cross-Servicing over 180 days delinquent and/or currently not collectible.';

COMMENT ON COLUMN treasury.tror.cs_inelig_bankruptcy_amt IS 'Amount of debt ineligible for Cross-Servicing in bankruptcy.';

COMMENT ON COLUMN treasury.tror.cs_inelig_bankruptcy_cnt IS 'Count of debt ineligible for Cross-Servicing in bankruptcy.';

COMMENT ON COLUMN treasury.tror.cs_inelig_forbear_appeal_amt IS 'Amount of debt ineligible for Cross-Servicing in forbearance or formal appeals process, including litigation.';

COMMENT ON COLUMN treasury.tror.cs_inelig_forbear_appeal_cnt IS 'Count of debt ineligible for Cross-Servicing in forbearance or formal appeals process, including litigation.';

COMMENT ON COLUMN treasury.tror.cs_inelig_foreclosure_amt IS 'Amount of debt ineligible for Cross-Servicing in foreclosure.';

COMMENT ON COLUMN treasury.tror.cs_inelig_foreclosure_cnt IS 'Count of debt ineligible for Cross-Servicing in foreclosure.';

COMMENT ON COLUMN treasury.tror.cs_inelig_other_amt IS 'Amount of other debt ineligible for Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.cs_inelig_other_cnt IS 'Count of other debt ineligible for Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.cs_elig_total_amt IS 'Total balance amount of debt eligible for referral to the Cross-Servicing Program.';

COMMENT ON COLUMN treasury.tror.cs_elig_total_cnt IS 'Total balance count of debt eligible for referral to the Cross-Servicing Program.';

COMMENT ON COLUMN treasury.tror.cs_expt_foreign_sovereign_amt IS 'Amount of foreign and sovereign government debt excepted from referral to the Cross-Servicing Program.';

COMMENT ON COLUMN treasury.tror.cs_expt_foreign_sovereign_cnt IS 'Count of foreign and sovereign government debt excepted from referral to the Cross-Servicing Program.';

COMMENT ON COLUMN treasury.tror.cs_expt_litigation_amt IS 'Amount of debt in litigation for enforced collection excepted from referral to the Cross-Servicing Program.';

COMMENT ON COLUMN treasury.tror.cs_expt_litigation_cnt IS 'Count of debt in litigation for enforced collection excepted from referral to the Cross-Servicing Program.';

COMMENT ON COLUMN treasury.tror.cs_expt_prv_cltn_agcy_amt IS 'Amount of debt at private collection agencies excepted from referral to the Cross-Servicing Program.';

COMMENT ON COLUMN treasury.tror.cs_expt_prv_cltn_agcy_cnt IS 'Count of debt at private collection agencies excepted from referral to the Cross-Servicing Program.';

COMMENT ON COLUMN treasury.tror.cs_expt_internal_offset_amt IS 'Amount of debt in the internal offset process excepted from referral to the Cross-Servicing Program.';

COMMENT ON COLUMN treasury.tror.cs_expt_internal_offset_cnt IS 'Count of debt in the internal offset process excepted from referral to the Cross-Servicing Program.';

COMMENT ON COLUMN treasury.tror.cs_expt_exempt_treasury_amt IS 'Amount of debt excepted by Treasury from referral to the Cross-Servicing Program.';

COMMENT ON COLUMN treasury.tror.cs_expt_exempt_treasury_cnt IS 'Count of debt excepted by Treasury from referral to the Cross-Servicing Program.';

COMMENT ON COLUMN treasury.tror.cs_expt_returned_amt IS 'Amount of debt returned from Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.cs_expt_returned_cnt IS 'Count of debt returned from Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.cs_expt_other_amt IS 'Amount of other debt excepted from referral to TOP.';

COMMENT ON COLUMN treasury.tror.cs_expt_other_cnt IS 'Count of other debt excepted from referral to TOP.';

COMMENT ON COLUMN treasury.tror.cs_expt_req_ref_amt IS 'Amount of debt required to be referred to Treasury or a designated debt collection center for Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.cs_expt_req_ref_cnt IS 'Count of debt required to be referred to Treasury or a designated debt collection center for Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.cs_expt_ref_amt IS 'Amount of debt referred to Treasury or a designated collection center for Cross-Servicing';

COMMENT ON COLUMN treasury.tror.cs_expt_ref_cnt IS 'Count of debt referred to Treasury or a designated collection center for Cross-Servicing';

COMMENT ON COLUMN treasury.tror.cs_referred_total_amt IS 'Total balance amount of debt to be referred to Treasury or a designated debt collection center for Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.cs_referred_total_cnt IS 'Total balance count of debt to be referred to Treasury or a designated debt collection center for Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_pca_amt IS 'Amount of delinquent debt collected by private collection agencies.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_pca_cnt IS 'Count of delinquent debt collected by private collection agencies.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_litigation_amt IS 'Amount of delinquent debt collected by litigation.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_litigation_cnt IS 'Count of delinquent debt collected by litigation.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_internal_amt IS 'Amount of delinquent debt collected by internal offset.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_internal_cnt IS 'Count of delinquent debt collected by internal offset.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_third_amt IS 'Amount of delinquent debt collected by third party.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_third_cnt IS 'Count of delinquent debt collected by third party.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_asset_amt IS 'Amount of delinquent debt collected by asset sales.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_asset_cnt IS 'Count of delinquent debt collected by asset sales.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_wage_amt IS 'Amount of delinquent debt collected by wage garnishment.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_wage_cnt IS 'Count of delinquent debt collected by wage garnishment.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_cs_amt IS 'Amount of delinquent debt collected by Treasury or a designated debt collection center through Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_cs_cnt IS 'Count of delinquent debt collected by Treasury or a designated debt collection center through Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_top_amt IS 'Amount of delinquent debt collected by Treasury Offset (TOP).';

COMMENT ON COLUMN treasury.tror.collected_ddebt_top_cnt IS 'Count of delinquent debt collected by Treasury Offset (TOP).';

COMMENT ON COLUMN treasury.tror.collected_ddebt_agency_amt IS 'Amount of delinquent debt collected by agencies.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_agency_cnt IS 'Count of delinquent debt collected by agencies.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_other_amt IS 'Amount of other delinquent debt collected.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_other_cnt IS 'Count of other delinquent debt collected.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_total_amt IS 'Total amount of delinquent debt collected.';

COMMENT ON COLUMN treasury.tror.collected_ddebt_total_cnt IS 'Total count of delinquent debt collected.';

COMMENT ON COLUMN treasury.tror.cnc_prv_cltn_agcy_amt IS 'Amount of currently not collectible debt at private collection agencies.';

COMMENT ON COLUMN treasury.tror.cnc_prv_cltn_agcy_cnt IS 'Count of currently not collectible debt at private collection agencies.';

COMMENT ON COLUMN treasury.tror.cnc_treas_cs_amt IS 'Amount of currently not collectible debt at Treasury or a designated debt collection center for Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.cnc_treas_cs_cnt IS 'Count of currently not collectible debt at Treasury or a designated debt collection center for Cross-Servicing.';

COMMENT ON COLUMN treasury.tror.cnc_treas_top_amt IS 'Amount of currently not collectible debt at Treasury for Offset (TOP).';

COMMENT ON COLUMN treasury.tror.cnc_treas_top_cnt IS 'Count of currently not collectible debt at Treasury for Offset (TOP).';

COMMENT ON COLUMN treasury.tror.cnc_other_amt IS 'Amount of other currently not collectible debt.';

COMMENT ON COLUMN treasury.tror.cnc_other_cnt IS 'Count of other currently not collectible debt.';

COMMENT ON COLUMN treasury.tror.cnc_total_amt IS 'Total amount of currently not collectible debt.';

COMMENT ON COLUMN treasury.tror.cnc_total_cnt IS 'Total count of currently not collectible debt.';

COMMENT ON COLUMN treasury.tror.cnc_closed_out_current_fy_amt IS 'Amount of currently not collectible debt closed out during the current fiscal year.';

COMMENT ON COLUMN treasury.tror.cnc_closed_out_current_fy_cnt IS 'Count of currently not collectible debt closed out during the current fiscal year.';

COMMENT ON COLUMN treasury.tror.closed_out_previous_cal_yr_amt IS 'Total amount of debt closed out during the previous calendar year.';

COMMENT ON COLUMN treasury.tror.closed_out_previous_cal_yr_cnt IS 'Total count of debt closed out during the previous calendar year.';

COMMENT ON COLUMN treasury.tror.reported_irs_1099c_amt IS 'Amount of debt closed out during the previous calendar year reported to the IRS on Form 1099-C.';

COMMENT ON COLUMN treasury.tror.reported_irs_1099c_cnt IS 'Count of debt closed out during the previous calendar year reported to the IRS on Form 1099-C.';

COMMENT ON COLUMN treasury.tror.not_required_irs_1099c_amt IS 'Amount of debt closed out during the previous calendar year not reported, eligible but not required (less than $600) to the IRS on Form 1099-C.';

COMMENT ON COLUMN treasury.tror.not_required_irs_1099c_cnt IS 'Count of debt closed out during the previous calendar year not reported, eligible but not required (less than $600) to the IRS on Form 1099-C.';

COMMENT ON COLUMN treasury.tror.not_reported_irs_1099c_amt IS 'Amount of debt closed out during the previous calendar year not reported to the IRS on Form 1099-C.';

COMMENT ON COLUMN treasury.tror.not_reported_irs_1099c_cnt IS 'Count of debt closed out during the previous calendar year not reported to the IRS on Form 1099-C.';

COMMENT ON COLUMN treasury.tror.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.upcoming_auctions (
	record_date DATE,
	security_type TEXT,
	security_term TEXT,
	reopening TEXT,
	cusip TEXT,
	offering_amt NUMERIC,
	announcemt_date DATE,
	auction_date DATE,
	issue_date DATE
);

COMMENT ON TABLE treasury.upcoming_auctions IS 'Treasury Securities Upcoming Auctions. Each row represents a Treasury security being auctioned/announced, which is represented by a unique CUSIP identifier. CUSIP and Issue Date are the unique identifiers.';

COMMENT ON COLUMN treasury.upcoming_auctions.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.upcoming_auctions.security_type IS 'The kind of marketable security that is being announced/auctioned. This is determined by the length to maturity.';

COMMENT ON COLUMN treasury.upcoming_auctions.security_term IS 'The term of the security.';

COMMENT ON COLUMN treasury.upcoming_auctions.reopening IS 'When additional amounts of previously issued securities are issued again rather than selling new issues of those securities. The reopened securities have the same maturity date and interest rate; however, as compared to the original securities, the reopened securities have a different issue date (which creates a shorter overall term), and usually, a different purchase price.';

COMMENT ON COLUMN treasury.upcoming_auctions.cusip IS 'A unique nine-character combination assigned to the security being announced/auctioned. They are provided by the CUSIP (Committee on Uniform Securities Identification Procedures) Service Bureau, which is operated by Standard & Poors for the American Bankers Association.';

COMMENT ON COLUMN treasury.upcoming_auctions.offering_amt IS 'The dollar amount offered for purchase of the security being announced/auctioned.';

COMMENT ON COLUMN treasury.upcoming_auctions.announcemt_date IS 'This is the date when notification the security being announced/auctioned is made to the public. This notification states the terms and conditions of the securities to be auctioned, including the auction date, offering amount, and auction format.';

COMMENT ON COLUMN treasury.upcoming_auctions.auction_date IS 'This is the date on which the auction of the security being announced/auctioned is held.';

COMMENT ON COLUMN treasury.upcoming_auctions.issue_date IS 'Date when security being announced/auctioned is delivered to the investor in exchange for payment';

CREATE TABLE IF NOT EXISTS treasury.upcoming_auctions_v2 (
	record_date DATE,
	security_type TEXT,
	security_term TEXT,
	reopening TEXT,
	cusip TEXT,
	offering_amt NUMERIC,
	announcemt_date DATE,
	comp_auction_close_date DATE,
	issue_date DATE
);

COMMENT ON TABLE treasury.upcoming_auctions_v2 IS 'Treasury Securities Upcoming Auctions (Updated). Each row represents a Treasury security being auctioned/announced, which is represented by a unique CUSIP identifier. CUSIP and Issue Date are the unique identifiers.';

COMMENT ON COLUMN treasury.upcoming_auctions_v2.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.upcoming_auctions_v2.security_type IS 'The type of security (Bill, Note, Bond). Cash Management Bills and indexed securities are further defined by the Type field.';

COMMENT ON COLUMN treasury.upcoming_auctions_v2.security_term IS 'The term of the security expressed in weeks for bills and years/months for coupons.';

COMMENT ON COLUMN treasury.upcoming_auctions_v2.reopening IS 'Indicates whether the security is an auction of an additional amount of an outstanding security.';

COMMENT ON COLUMN treasury.upcoming_auctions_v2.cusip IS 'The unique Committee on Uniform Security Identification Procedures (CUSIP) code assigned to each security.';

COMMENT ON COLUMN treasury.upcoming_auctions_v2.offering_amt IS 'The dollar amount offered for purchase of the security being announced.';

COMMENT ON COLUMN treasury.upcoming_auctions_v2.announcemt_date IS 'The date that the security''s auction details are announced to the public.';

COMMENT ON COLUMN treasury.upcoming_auctions_v2.comp_auction_close_date IS 'The auction date of the security being announced. The date that competitive bidding closes. Noncompetitive bidding may close prior to the auction date.';

COMMENT ON COLUMN treasury.upcoming_auctions_v2.issue_date IS 'Date when the security is delivered to the investor in exchange for payment.';

CREATE TABLE IF NOT EXISTS treasury.uranium_decommissioning_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.uranium_decommissioning_fund_expected IS 'Uranium Enrichment Decontamination and Decommissioning Fund Expected Cond. and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_expected.fiscal_year_expected_thous_amt IS 'Amount associated with Line Item Description Or Code. (in Thousands)';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.uranium_decommissioning_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.uranium_decommissioning_fund_results IS 'Uranium Enrichment Decontamination and Decommissioning Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.uranium_decommissioning_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.us_victims_state_sponsored_terrorism_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.us_victims_state_sponsored_terrorism_fund_expected IS 'United States Victims of State Sponsored Terrorism Fund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_expected.fiscal_year_expected_thous_amt IS 'Amount associated with Line Item Description Or Code. (in Thousands)';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.us_victims_state_sponsored_terrorism_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.us_victims_state_sponsored_terrorism_fund_results IS 'United States Victims of State Sponsored Terrorism Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.us_victims_state_sponsored_terrorism_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.uscc1_amounts_outstanding_circulation (
	record_date DATE,
	currency_coins_as_of_date DATE,
	currency_coins_category_desc TEXT,
	total_currency_coins_amt NUMERIC,
	total_currency_amt NUMERIC,
	federal_reserve_notes_amt NUMERIC,
	us_notes_amt NUMERIC,
	currency_no_longer_issued_amt NUMERIC,
	total_coins_amt NUMERIC,
	dollar_coins_amt NUMERIC,
	fractional_coins_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.uscc1_amounts_outstanding_circulation IS 'USCC-1 - Amounts Outstanding and in Circulation. Each row represents U.S. currency and coins outstanding, in circulation, and held by the Treasury and Federal Reserve Banks.';

COMMENT ON COLUMN treasury.uscc1_amounts_outstanding_circulation.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.uscc1_amounts_outstanding_circulation.currency_coins_as_of_date IS 'The date reflective of when currency and coins amounts were reported.';

COMMENT ON COLUMN treasury.uscc1_amounts_outstanding_circulation.currency_coins_category_desc IS 'The category of currency and coins. This can be amounts outstanding, less amounts held by the Treasurty and FRBs, and the amount in circulation.';

COMMENT ON COLUMN treasury.uscc1_amounts_outstanding_circulation.total_currency_coins_amt IS 'Total amount of currency and coins.';

COMMENT ON COLUMN treasury.uscc1_amounts_outstanding_circulation.total_currency_amt IS 'Total amount of currency.';

COMMENT ON COLUMN treasury.uscc1_amounts_outstanding_circulation.federal_reserve_notes_amt IS 'Total amount of currency issued as Federal Reserve notes.';

COMMENT ON COLUMN treasury.uscc1_amounts_outstanding_circulation.us_notes_amt IS 'Total amount of currency issued as U.S. notes.';

COMMENT ON COLUMN treasury.uscc1_amounts_outstanding_circulation.currency_no_longer_issued_amt IS 'Total amount of currency no longer issued.';

COMMENT ON COLUMN treasury.uscc1_amounts_outstanding_circulation.total_coins_amt IS 'Total amount of coins.';

COMMENT ON COLUMN treasury.uscc1_amounts_outstanding_circulation.dollar_coins_amt IS 'Total amount of dollar coins. Excludes coins sold to collectors at premium prices. Includes standard silver dollars.';

COMMENT ON COLUMN treasury.uscc1_amounts_outstanding_circulation.fractional_coins_amt IS 'Total amount of fractional coins.';

COMMENT ON COLUMN treasury.uscc1_amounts_outstanding_circulation.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.uscc2_amounts_outstanding_circulation (
	record_date DATE,
	currency_as_of_date DATE,
	currency_denom TEXT,
	total_currency_amt NUMERIC,
	federal_reserve_notes_amt NUMERIC,
	us_notes_amt NUMERIC,
	currency_no_longer_issued_amt NUMERIC,
	per_capita_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.uscc2_amounts_outstanding_circulation IS 'USCC-2 - Amounts Outstanding and in Circulation. Each row represents amounts of each U.S. currency denomination in circulation and oustanding.';

COMMENT ON COLUMN treasury.uscc2_amounts_outstanding_circulation.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.uscc2_amounts_outstanding_circulation.currency_as_of_date IS 'The date reflective of when currency amounts were reported.';

COMMENT ON COLUMN treasury.uscc2_amounts_outstanding_circulation.currency_denom IS 'Denomination of currency in circulation.';

COMMENT ON COLUMN treasury.uscc2_amounts_outstanding_circulation.total_currency_amt IS 'Total amount of currency.';

COMMENT ON COLUMN treasury.uscc2_amounts_outstanding_circulation.federal_reserve_notes_amt IS 'Total amount of currency issued as Federal Reserve notes.';

COMMENT ON COLUMN treasury.uscc2_amounts_outstanding_circulation.us_notes_amt IS 'Total amount of currency issued as U.S. notes.';

COMMENT ON COLUMN treasury.uscc2_amounts_outstanding_circulation.currency_no_longer_issued_amt IS 'Total amount of currency no longer issued.';

COMMENT ON COLUMN treasury.uscc2_amounts_outstanding_circulation.per_capita_amt IS 'Estimated average of currency and coin held by each individual, using estimates of population from the Bureau of the Census.';

COMMENT ON COLUMN treasury.uscc2_amounts_outstanding_circulation.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.utf_account_balances (
	acct_statement TEXT,
	eff_date DATE,
	shares_per_par NUMERIC,
	balance_type TEXT,
	acct_nbr TEXT,
	acct_desc TEXT,
	report_type TEXT,
	record_fiscal_year SMALLINT,
	record_fiscal_quarter SMALLINT,
	record_calendar_year SMALLINT,
	record_calendar_quarter SMALLINT,
	record_calendar_month SMALLINT,
	record_calendar_day SMALLINT
);

COMMENT ON TABLE treasury.utf_account_balances IS 'Account Balances. Each line item represents the monthly beginning or ending balance for a specific account statement number.';

COMMENT ON COLUMN treasury.utf_account_balances.acct_statement IS 'The account number assigned to the State selected for Choose an Account.';

COMMENT ON COLUMN treasury.utf_account_balances.eff_date IS 'The effective date of the actual activity populated on the line.';

COMMENT ON COLUMN treasury.utf_account_balances.shares_per_par IS 'The beginning or ending balance for the account in the given month.';

COMMENT ON COLUMN treasury.utf_account_balances.balance_type IS 'Represents whether the Shares / Par represents a beginning or ending balance.';

COMMENT ON COLUMN treasury.utf_account_balances.acct_nbr IS 'Represents the state code or federal value selected for a specific account statement.';

COMMENT ON COLUMN treasury.utf_account_balances.acct_desc IS 'The description of the state code or federal value selected for a specific account statement.';

COMMENT ON COLUMN treasury.utf_account_balances.report_type IS 'Represents whether the transaction is associated with a state or federal account statement.';

COMMENT ON COLUMN treasury.utf_account_balances.record_fiscal_year IS 'The fiscal year associated with record_date. The federal government''s fiscal year runs from October 1 to September 30.';

COMMENT ON COLUMN treasury.utf_account_balances.record_fiscal_quarter IS 'The fiscal quarter associated with record_date. For the federal government these quarters are: Q1 - October to December, Q2 - January to March, Q3 - April to June, Q4 - July to September.';

COMMENT ON COLUMN treasury.utf_account_balances.record_calendar_year IS 'The calendar year associated with record_date.';

COMMENT ON COLUMN treasury.utf_account_balances.record_calendar_quarter IS 'The calendar quarter associated with record_date.';

COMMENT ON COLUMN treasury.utf_account_balances.record_calendar_month IS 'The calendar month associated with record_date.';

COMMENT ON COLUMN treasury.utf_account_balances.record_calendar_day IS 'The calendar day associated with record_date.';

CREATE TABLE IF NOT EXISTS treasury.utf_account_statement (
	acct_statement TEXT,
	eff_date DATE,
	shares_per_par NUMERIC,
	trans_cd TEXT,
	trans_desc_cd TEXT,
	memo_nbr TEXT,
	location_cd TEXT,
	acct_nbr TEXT,
	acct_desc TEXT,
	report_type TEXT,
	record_fiscal_year SMALLINT,
	record_fiscal_quarter SMALLINT,
	record_calendar_year SMALLINT,
	record_calendar_quarter SMALLINT,
	record_calendar_month SMALLINT,
	record_calendar_day SMALLINT
);

CREATE INDEX IF NOT EXISTS utf_account_statement_eff_date_idx ON treasury.utf_account_statement (eff_date);

COMMENT ON TABLE treasury.utf_account_statement IS 'Account Statement. Each line item represents a transaction description''s shares/par for a specific account statement number.';

COMMENT ON COLUMN treasury.utf_account_statement.acct_statement IS 'The account number assigned to the State selected for Choose an Account.';

COMMENT ON COLUMN treasury.utf_account_statement.eff_date IS 'The effective date of the actual activity populated on the line.';

COMMENT ON COLUMN treasury.utf_account_statement.shares_per_par IS 'The debit or credit amount associated with the transaction.';

COMMENT ON COLUMN treasury.utf_account_statement.trans_cd IS 'The code associated with the transaction description.';

COMMENT ON COLUMN treasury.utf_account_statement.trans_desc_cd IS 'The description of the transaction code.';

COMMENT ON COLUMN treasury.utf_account_statement.memo_nbr IS 'The memo number for a specific transaction.';

COMMENT ON COLUMN treasury.utf_account_statement.location_cd IS 'The 2 digit state code representing the location of the transaction.';

COMMENT ON COLUMN treasury.utf_account_statement.acct_nbr IS 'Represents the state code or federal value selected for a specific account statement.';

COMMENT ON COLUMN treasury.utf_account_statement.acct_desc IS 'The description of the state code or federal value selected for a specific account statement.';

COMMENT ON COLUMN treasury.utf_account_statement.report_type IS 'Represents whether the transaction is associated with a state or federal account statement.';

COMMENT ON COLUMN treasury.utf_account_statement.record_fiscal_year IS 'The fiscal year associated with record_date. The federal government''s fiscal year runs from October 1 to September 30.';

COMMENT ON COLUMN treasury.utf_account_statement.record_fiscal_quarter IS 'The fiscal quarter associated with record_date. For the federal government these quarters are: Q1 - October to December, Q2 - January to March, Q3 - April to June, Q4 - July to September.';

COMMENT ON COLUMN treasury.utf_account_statement.record_calendar_year IS 'The calendar year associated with record_date.';

COMMENT ON COLUMN treasury.utf_account_statement.record_calendar_quarter IS 'The calendar quarter associated with record_date.';

COMMENT ON COLUMN treasury.utf_account_statement.record_calendar_month IS 'The calendar month associated with record_date.';

COMMENT ON COLUMN treasury.utf_account_statement.record_calendar_day IS 'The calendar day associated with record_date.';

CREATE TABLE IF NOT EXISTS treasury.utf_federal_activity_statement (
	fed_act_statement TEXT,
	eff_date DATE,
	shares_per_par NUMERIC,
	trans_desc_cd TEXT,
	memo_nbr TEXT,
	location_cd TEXT,
	acct_desc TEXT,
	acct_nbr TEXT,
	record_fiscal_year SMALLINT,
	record_fiscal_quarter SMALLINT,
	record_calendar_year SMALLINT,
	record_calendar_quarter SMALLINT,
	record_calendar_month SMALLINT,
	record_calendar_day SMALLINT
);

CREATE INDEX IF NOT EXISTS utf_federal_activity_statement_eff_date_idx ON treasury.utf_federal_activity_statement (eff_date);

COMMENT ON TABLE treasury.utf_federal_activity_statement IS 'Federal Activity Statement. Each line item represents a transaction description''s shares/par for a specific federal activity statement number.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.fed_act_statement IS 'The account number assigned to the State selected for Choose an Account.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.eff_date IS 'The effective date of the actual activity populated on the line.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.shares_per_par IS 'The debit or credit amount associated with the transaction.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.trans_desc_cd IS 'The description of the transaction code.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.memo_nbr IS 'The memo number for a specific transaction.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.location_cd IS 'The 2 digit state code representing the location of the transaction.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.acct_desc IS 'The description of the state code or federal value selected for a specific federal activity statement.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.acct_nbr IS 'Represents the state code or federal value selected for a specific federal activity statement.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.record_fiscal_year IS 'The fiscal year associated with record_date. The federal government''s fiscal year runs from October 1 to September 30.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.record_fiscal_quarter IS 'The fiscal quarter associated with record_date. For the federal government these quarters are: Q1 - October to December, Q2 - January to March, Q3 - April to June, Q4 - July to September.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.record_calendar_year IS 'The calendar year associated with record_date.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.record_calendar_quarter IS 'The calendar quarter associated with record_date.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.record_calendar_month IS 'The calendar month associated with record_date.';

COMMENT ON COLUMN treasury.utf_federal_activity_statement.record_calendar_day IS 'The calendar day associated with record_date.';

CREATE TABLE IF NOT EXISTS treasury.utf_qtr_yields (
	record_date DATE,
	quarter_desc TEXT,
	yield_pct NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.utf_qtr_yields IS 'Unemployment Trust Fund: Quarterly Yields. Each row represents the Unemployment Trust Funds yield for each quarter listed.';

COMMENT ON COLUMN treasury.utf_qtr_yields.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.utf_qtr_yields.quarter_desc IS 'The quarter associated with the yield.';

COMMENT ON COLUMN treasury.utf_qtr_yields.yield_pct IS 'The quarterly yield amount calculated.';

COMMENT ON COLUMN treasury.utf_qtr_yields.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.utf_transaction_statement (
	trans_statement TEXT,
	eff_date DATE,
	shares_per_par NUMERIC,
	trans_desc_cd TEXT,
	memo_nbr TEXT,
	location_cd TEXT,
	acct_nbr TEXT,
	acct_desc TEXT,
	report_type TEXT,
	record_fiscal_year SMALLINT,
	record_fiscal_quarter SMALLINT,
	record_calendar_year SMALLINT,
	record_calendar_quarter SMALLINT,
	record_calendar_month SMALLINT,
	record_calendar_day SMALLINT
);

CREATE INDEX IF NOT EXISTS utf_transaction_statement_eff_date_idx ON treasury.utf_transaction_statement (eff_date);

COMMENT ON TABLE treasury.utf_transaction_statement IS 'Transaction Statement. Each line item represents a transaction description''s shares/par for a specific transaction statement number.';

COMMENT ON COLUMN treasury.utf_transaction_statement.trans_statement IS 'The account number assigned to the State selected for Choose an Account.';

COMMENT ON COLUMN treasury.utf_transaction_statement.eff_date IS 'The effective date of the actual activity populated on the line.';

COMMENT ON COLUMN treasury.utf_transaction_statement.shares_per_par IS 'The debit or credit amount associated with the transaction.';

COMMENT ON COLUMN treasury.utf_transaction_statement.trans_desc_cd IS 'The description of the transaction code.';

COMMENT ON COLUMN treasury.utf_transaction_statement.memo_nbr IS 'The memo number for a specific transaction.';

COMMENT ON COLUMN treasury.utf_transaction_statement.location_cd IS 'The 2 digit state code representing the location of the transaction.';

COMMENT ON COLUMN treasury.utf_transaction_statement.acct_nbr IS 'Represents the state code or federal value selected for a specific transaction statement.';

COMMENT ON COLUMN treasury.utf_transaction_statement.acct_desc IS 'The description of the state code or federal value selected for a specific transaction statement.';

COMMENT ON COLUMN treasury.utf_transaction_statement.report_type IS 'Represents whether the transaction is associated with a state or federal account statement.';

COMMENT ON COLUMN treasury.utf_transaction_statement.record_fiscal_year IS 'The fiscal year associated with record_date. The federal government''s fiscal year runs from October 1 to September 30.';

COMMENT ON COLUMN treasury.utf_transaction_statement.record_fiscal_quarter IS 'The fiscal quarter associated with record_date. For the federal government these quarters are: Q1 - October to December, Q2 - January to March, Q3 - April to June, Q4 - July to September.';

COMMENT ON COLUMN treasury.utf_transaction_statement.record_calendar_year IS 'The calendar year associated with record_date.';

COMMENT ON COLUMN treasury.utf_transaction_statement.record_calendar_quarter IS 'The calendar quarter associated with record_date.';

COMMENT ON COLUMN treasury.utf_transaction_statement.record_calendar_month IS 'The calendar month associated with record_date.';

COMMENT ON COLUMN treasury.utf_transaction_statement.record_calendar_day IS 'The calendar day associated with record_date.';

CREATE TABLE IF NOT EXISTS treasury.utf_transaction_subtotals (
	trans_statement TEXT,
	eff_date DATE,
	trans_desc_cd TEXT,
	shares_per_par NUMERIC,
	acct_nbr TEXT,
	acct_desc TEXT,
	report_type TEXT,
	record_fiscal_year SMALLINT,
	record_fiscal_quarter SMALLINT,
	record_calendar_year SMALLINT,
	record_calendar_quarter SMALLINT,
	record_calendar_month SMALLINT,
	record_calendar_day SMALLINT
);

CREATE INDEX IF NOT EXISTS utf_transaction_subtotals_eff_date_idx ON treasury.utf_transaction_subtotals (eff_date);

COMMENT ON TABLE treasury.utf_transaction_subtotals IS 'Transaction Subtotals. Each line item represents the monthly subtotal for a specific transaction description code for a specific account statement number.';

COMMENT ON COLUMN treasury.utf_transaction_subtotals.trans_statement IS 'The account number assigned to the State selected for Choose an Account.';

COMMENT ON COLUMN treasury.utf_transaction_subtotals.eff_date IS 'The effective date of the actual activity populated on the line.';

COMMENT ON COLUMN treasury.utf_transaction_subtotals.trans_desc_cd IS 'The description of the transaction code.';

COMMENT ON COLUMN treasury.utf_transaction_subtotals.shares_per_par IS 'The monthly subtotal for the associated transaction code for a specific account.';

COMMENT ON COLUMN treasury.utf_transaction_subtotals.acct_nbr IS 'Represents the state code or federal value selected for a specific transaction statement.';

COMMENT ON COLUMN treasury.utf_transaction_subtotals.acct_desc IS 'The description of the state code or federal value selected for a specific transaction statement.';

COMMENT ON COLUMN treasury.utf_transaction_subtotals.report_type IS 'Represents whether the transaction is associated with a state or federal account statement.';

COMMENT ON COLUMN treasury.utf_transaction_subtotals.record_fiscal_year IS 'The fiscal year associated with record_date. The federal government''s fiscal year runs from October 1 to September 30.';

COMMENT ON COLUMN treasury.utf_transaction_subtotals.record_fiscal_quarter IS 'The fiscal quarter associated with record_date. For the federal government these quarters are: Q1 - October to December, Q2 - January to March, Q3 - April to June, Q4 - July to September.';

COMMENT ON COLUMN treasury.utf_transaction_subtotals.record_calendar_year IS 'The calendar year associated with record_date.';

COMMENT ON COLUMN treasury.utf_transaction_subtotals.record_calendar_quarter IS 'The calendar quarter associated with record_date.';

COMMENT ON COLUMN treasury.utf_transaction_subtotals.record_calendar_month IS 'The calendar month associated with record_date.';

COMMENT ON COLUMN treasury.utf_transaction_subtotals.record_calendar_day IS 'The calendar day associated with record_date.';

CREATE TABLE IF NOT EXISTS treasury.vaccine_injury_compensation_trust_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.vaccine_injury_compensation_trust_fund_expected IS 'Vaccine Injury Compensation Trust Fund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_expected.fiscal_year_expected_thous_amt IS 'Amount associated with Line Item Description Or Code. (in Thousands)';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.vaccine_injury_compensation_trust_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.vaccine_injury_compensation_trust_fund_results IS 'Vaccine Injury Compensation Trust Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_results.fiscal_year_amt IS 'Amount associated with Line Item Description Or Code.';

COMMENT ON COLUMN treasury.vaccine_injury_compensation_trust_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.wool_research_trust_fund_expected (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_expected_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.wool_research_trust_fund_expected IS 'Wool Research, Development, and Promotion Trust Fund Expected Condition and Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.wool_research_trust_fund_expected.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.wool_research_trust_fund_expected.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.wool_research_trust_fund_expected.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.wool_research_trust_fund_expected.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.wool_research_trust_fund_expected.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.wool_research_trust_fund_expected.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.wool_research_trust_fund_expected.fiscal_year_expected_thous_amt IS 'Amount associated with Line Item Description Or Code. (in Thousands)';

COMMENT ON COLUMN treasury.wool_research_trust_fund_expected.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.';

CREATE TABLE IF NOT EXISTS treasury.wool_research_trust_fund_results (
	record_date DATE,
	fiscal_year SMALLINT,
	table_nbr TEXT,
	table_nm TEXT,
	account_desc TEXT,
	component_desc TEXT,
	fiscal_year_thous_amt NUMERIC,
	src_line_nbr BIGINT
);

COMMENT ON TABLE treasury.wool_research_trust_fund_results IS 'Wool Research, Development, and Promotion Trust Fund Results of Operations. Each row represents the amount of a receipt, transfer, expense, or balance.';

COMMENT ON COLUMN treasury.wool_research_trust_fund_results.record_date IS 'The date that data was published.';

COMMENT ON COLUMN treasury.wool_research_trust_fund_results.fiscal_year IS 'The fiscal year in question.';

COMMENT ON COLUMN treasury.wool_research_trust_fund_results.table_nbr IS 'The Table Number';

COMMENT ON COLUMN treasury.wool_research_trust_fund_results.table_nm IS 'The Table Name';

COMMENT ON COLUMN treasury.wool_research_trust_fund_results.account_desc IS 'Either an operating, budget, or other line item. Operating line items include net operating cost, as well as components of net operating cost not part of the budget deficit. Budget line items include the budget deficit, as well as components of the budget deficit that are not part of net operating cost. Line items categorized as other are adjustments to beginning net position and all other reconciling items.';

COMMENT ON COLUMN treasury.wool_research_trust_fund_results.component_desc IS 'Net operating cost components include excess accrual-basis expenses over budget outlays, amortized expenses not included in budget outlays, other expenses not reported as budget outlays, excess accrual-basis revenues over budget receipts, and other losses (gains if negative) and cost (revenue if negative) that are not budget receipts categorized as other revenue. Budget deficit components include budget receipts and outlays not included in net operating cost.';

COMMENT ON COLUMN treasury.wool_research_trust_fund_results.fiscal_year_thous_amt IS 'Amount associated with Line Item Description Or Code. (in Thousands)';

COMMENT ON COLUMN treasury.wool_research_trust_fund_results.src_line_nbr IS 'Indicates the row of the corresponding table where the data point can be found.'
