# IPO Digest — Plan & What's Left

Daily IPO tracker for the group: scrapes GMP + official NSE data, computes a
weighted apply/avoid score per IPO, and sends a Telegram digest. This doc is
the map for anyone picking up the remaining work — see `CRITERIA_SPEC.md` for
the detailed spec (data source + rubric) behind each scoring criterion below.

## Current state

**Working end-to-end today:**
- GMP scraping from investorgain.com (`scraper/app/fetcher.py`/`parser.py`), including GMP% — the number that's actually comparable across IPOs at different price bands
- Official NSE data (`scraper/app/nse.py`): RHP link, lead managers, registrar, fresh-issue/OFS split, category-wise QIB/NII/Retail subscription
- A weighted scoring engine (`scraper/app/scoring.py`) — `GET /digest` returns a 0-100 score, a verdict (strong_apply / apply / watch / avoid / unscored), and allotment odds per IPO
- Live-editable weights: `GET/PUT /weights` + a page at `GET /weights/ui` — edit a weight, it applies on the next digest, no restart, no deploy
- A full dashboard at `GET /dashboard` — every criterion at a glance per IPO, including every raw NSE field, so nobody has to open investorgain/NSE/the RHP separately
- Telegram delivery via n8n, showing verdict/score/GMP%/allotment odds

**Only 3 of ~13 criteria have a real scorer right now: GMP, QIB Subscription, Size/Type.** Everything else is configured in the `scoring_weights` table (so it's visible and ready to wire up) but deliberately excluded from the score until it has real data — never faked as 0. QIB Subscription and Size/Type also currently have their **weight set to 0.0** — the code can score them, but nobody's decided how much they should count yet.

## What's left to implement

**1. WhatsApp delivery.** Still Telegram-only via n8n. This was the original goal of the project and hasn't been touched since the scraper/scoring work started — probably worth doing early, since everything else builds on top of the digest this already produces.

**2. RHP content extraction — unlocks 3 criteria at once.** We fetch the RHP PDF (`nse.py` gives the direct link), but nothing reads it yet. Needs an LLM-extraction step: find the relevant chapter, feed it to a model, get structured output back.
   - **Financial Growth** — revenue/EBITDA/profit growth, debt %, net cash from operations, across past years
   - **IPO Use of Funds** — the objects-of-issue table (debt repayment vs. expansion vs. working capital)
   - **Promoter & Governance** (legal part) — outstanding litigation / red flags from the RHP's litigation chapter

**3. Anchor investor detail.** We already have the *percentage* of the issue that's anchor-allocated (from NSE's issue-size text). The *named* anchor list + individual allocation amounts live in a separate zip NSE also links (`Anchor Allocation Report`) — unparsed.

**4. Business Quality.** No rubric exists yet — this is on the team to define (what actually makes a business "good": customer concentration risk, recurring vs. one-off revenue, competitive moat, etc.) before any code can score it. Blocked on a decision, not on engineering.

**5. Industry Outlook + Valuation vs Peers.** Both need the same missing piece: a financial-data source for a given IPO's listed peers (P/E, EV/EBITDA, revenue comparison), plus a way to identify who the peers actually are (sometimes the RHP names them, sometimes not). Worth building together since they share the same data dependency.

**6. Media/Broker/Independent Research.** The hardest one — no API or aggregator exists for broker research notes (Angel One, ICICI Securities, etc.), they're gated PDFs on each broker's own portal. Realistic approach: a manual-input mechanism (paste a link/excerpt) + an LLM summarization step to turn that into a stance. Won't ever be a clean scrape.

**7. Market Conditions** (Nifty trend, India VIX, FII flow). Probably the easiest of the remaining ones — NSE publishes Nifty/VIX data directly — just not wired up yet. FII flow needs a small separate source (NSE/SEBI's daily FII/FPI figures).

**8. The Retail/HNI/QIB compound rule.** We now have the underlying category-wise subscription numbers (via NSE), but the original spec — "GMP 50%+ AND NII relatively low AND QIB very strong AND Retail extremely high" — was never turned into exact thresholds. Needs those defined, then it's a small function, probably surfaced as a flag rather than folded into the weighted score (same treatment as allotment odds).

## Decisions needed from the team (not code)

- Actual weight values for QIB Subscription and Size/Type (currently 0.0)
- The Business Quality rubric (§4 above)
- Exact thresholds for the compound subscription-pattern rule (§8 above)
- Deployment target — `DEPLOY.md` targets a Docker-Compose VPS; if that changes, update it there

## Where things live

- `CRITERIA_SPEC.md` — the full per-criterion data-sourcing spec, with an honest automatability read for everything not yet built
- `scraper/app/scoring.py` — the scoring engine; add a function + register it in `SCORERS` to wire up a new criterion
- `scraper/app/nse.py` — NSE fetching/parsing; the model for how to add another external data source
- `DEPLOY.md` — deployment runbook (VPS + Docker Compose + Caddy)
- `README.md` — local dev setup
