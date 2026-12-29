# Government Provider Rate Limits, `robots.txt` & Polite Access Policy (2026-12-29)

Linked to Linear **`CLO-316`** / GitHub **#374**.

## Standing Rules

1. **Respect `robots.txt`, stated crawl delays, API quotas, and publisher firewalls.** Never bypass a firewall, WAF, rate limit, or CAPTCHA.
2. **Pace both directory listings *and* file downloads.** (Fixed in `census_files.py`: `select_files` / `_entries_in` now honor `product.pause` between subfolder listings, not only after downloads.)
3. **Prefer official bulk files over thousands of API requests**, retain SHA-256 bytes locally so we never re-fetch unchanged data, and always send an honest identifying `User-Agent`.
4. **Stop and back off on `429`, `403`, or WAF rejection pages.** Log the exact URL and retry only in a quieter window.

## Verified `robots.txt` & Observed Limits (checked live 2026-12-29)

| Provider / Host | `robots.txt` Crawl-delay / Key Notes | Observed Limit / Policy | Repo Handling |
|---|---|---|---|
| `www2.census.gov` | Specific bots disallowed; `Applebot: Crawl-delay: 30` | WAF/firewall rejects rapid sequential subfolder listings (blocked `decennial_pl` preview on `Iowa/` at 0s pause on 2026-12-29). | `inventory/census_files.yaml` sets `pause: 20` on `decennial_pl`; `census_files.py` pauses between every folder listing, every named file and every download. A slow rerun with the 20-second pause was refused at the same page, and so was a single request later the same day, while `Idaho/` and the file `Iowa/ia2020.pl.zip` answered 200: the page is refused, not the pace. The 53 files are therefore named in the catalog and that page is not asked for. |
| `api.census.gov` | WAF rejected direct `/robots.txt` fetch without normal API path | Key-recommended (`CENSUS_API_KEY`); 500 req/day without key. | Prefer `www2.census.gov` bulk archives over API paging whenever published. |
| `api.congress.gov` | API key required (`API_KEY_MISSING` on unauthenticated calls) | Documented key quota (5,000 req/hr typical) + `429` turnstile. | `congress_api.congress_wait` backs off on `429`, connection drops (10 tries), and `5xx` (5 tries). |
| `data.cdc.gov` | `User-agent: *` → **`Crawl-delay: 1`**; search/filter `/browse?*` query strings disallowed | Socrata v3 bulk CSV exports supported. | Stream official bulk CSV exports directly; honor ≥1s delay between endpoints. |
| `www.fec.gov` | `usasearch: Crawl-delay: 2`; filtered `/data/*/?*` search pages disallowed | Prefer bulk ZIPs at `fec.gov/files/bulk-downloads/` over HTML scraping. | Bulk download connectors retain ZIPs; no scraping of disallowed filtered pages. |
| `www.epa.gov` | Standard `User-agent: *` allowing static assets; bulk downloads preferred | Bulk ZIPs (`echo_exporter.zip`, `case_downloads.zip`, SDWA/TRI). | Single-archive streaming via `COPY`; no crawling of interactive dashboards. |
| `efdsearch.senate.gov` | Interactive eFD portal; no bulk CSV | Rate-sensitive HTML pages. | Retain every fetched PTR HTML page locally by SHA-256 (`senate_trades.py`) so reruns never re-fetch completed reports. |
