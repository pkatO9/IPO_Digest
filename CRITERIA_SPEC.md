# Full criteria spec (from Aniruddh, 2026-07-13) + automatability assessment

Source-of-truth detail for every non-GMP criterion in `scoring_weights`, as specified by the team, plus an honest read on how automatable each actually is given what we've already confirmed works (NSE's `ipo-detail` API, the RHP zip link, investorgain's JSON feed — see `PLAN.md` for current status and what's left).

Bucketed by effort, since this determines what order to build them in:

## Bucket A — quick wins (NSE integration only, no PDF/LLM needed)

Blocked only on wiring up NSE's `ipo-detail` API (not built yet, but every field below was already confirmed present in that response during earlier research).

| Criterion | Spec | Source |
|---|---|---|
| **Size/Type** | Fresh Issue vs. Offer-for-Sale split, SME vs. Mainboard | `is_sme` already exists; Fresh/OFS amounts are in NSE's `issueInfo` text ("Fresh Issue aggregating up to Rs. X... and Offer for Sale aggregating up to Rs. Y") — needs parsing out of that string |
| **QIB Subscription** | Fetch daily, same as other subscription numbers | NSE's `bidDetails` already returns this broken out by category (QIB/NII/RII), more granular than investorgain's single multiple |
| **Retail/HNI/QIB pattern** | The compound heuristic (GMP 50%+ AND NII low AND QIB very strong AND Retail very high) | Same NSE `bidDetails` category breakdown |
| **Market Conditions** | Nifty trend, India VIX, FII flow | Nifty/VIX are NSE's own index data (`bshada/nse-bse-api` has `fetch_historical_vix_data`/`fetch_historical_index_data` — confirms the data exists at NSE, not a third party). FII flow needs one more small source (NSE/SEBI publish daily FII/FPI provisional figures) — not yet located precisely, but a known public data point, not paywalled |
| **Anchor Investors (the % + issue-size part)** | % of issue size subscribed by anchors | NSE's `issueInfo` already states the anchor portion in equity shares; % of issue size is a one-line calc once that's parsed |

## Bucket B — needs the RHP + an LLM reading step (RHP fetch is solved, extraction isn't)

| Criterion | Spec | Why it's harder |
|---|---|---|
| **Financial Growth** | From RHP's financial statements chapter: revenue growth, EBITDA growth, net profit growth, debt %, net cash from operations, across past few years | RHP financial tables are long, multi-year, formatted differently per company (and sometimes scanned/image PDF pages, not text). Realistic path: fetch RHP (solved), locate the financials chapter by heading, feed it to an LLM to extract the specific line items rather than trying to regex/table-parse it directly |
| **IPO Use of Funds** | The "objects of the issue" table — what they're actually doing with the money | Same pattern: chapter is reliably findable, but the actual table needs an LLM to summarize since format varies |
| **Promoter & Governance (legal/litigation part)** | RHP's litigation chapter — outstanding legal cases, red flags | Same pattern. The *is-the-promoter-selling* part is actually Bucket A — it's just the OFS amount from NSE's issue-size text. The *why* isn't disclosed in a structured way anywhere; realistically this stays a judgment call an LLM (or a human) makes after reading the RHP, not a fetchable fact |
| **Anchor Investors (the "who / how much each" part)** | Major anchor names and individual allocation amounts | NSE's `ipo-detail` response includes an "Anchor Allocation Report" zip link (confirmed present earlier) — but its contents are a PDF/table that needs parsing, likely LLM-assisted given inconsistent formatting |

## Bucket C — hardest; may not be cleanly automatable at all

| Criterion | Spec | The actual problem |
|---|---|---|
| **Business Quality** | *(left blank in the spec — still no rubric defined)* | This isn't a tooling problem, it's that nobody's written down what "good business quality" means yet in checkable terms. Needs the team to define criteria before any code can score it — flagged as an open question since the original plan and still open |
| **Industry Outlook** | P/E, EV/EBITDA of listed peers/rivals, operating metrics, revenue comparison | Two hard sub-problems: (1) *which* companies count as peers for a given IPO — sometimes the RHP names them explicitly, sometimes not, (2) a financial-data source for those peers' live P/E/EV-EBITDA, which isn't investorgain or NSE's IPO endpoint — likely screener.in or NSE's general equity-quote endpoints, not yet explored for this use |
| **Media/Broker/Independent Research** | 2 independent analysts (Chittorgarh's own rating + one more — "dilip chittorgarh person," name unclear, worth double-checking who exactly) + 5 big brokers (Angel One, ICICI Securities, Morgan Stanley-type houses) | This is the least automatable of all of them. Broker research notes are typically PDFs/posts on each broker's own research portal, often behind a client login, with no shared aggregator or API. Chittorgarh's own reviewer-rating page exists (found earlier) but is still behind an un-cracked hidden API (same class of problem as the RHP index page). Realistic path is manual link-paste + LLM summarization per IPO, not a scraper — flagging now so nobody expects this one to "just work" like GMP does |

## One thing to clarify

In #6, "independent research" mentions "**dilip chittorgarh person**" — I read this as a specific named analyst, but I'm not certain who. Worth double-checking the exact name/site before I go looking for their content (same issue as verifying S P Tulsian's site actually existed before building around it).
