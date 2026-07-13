# IPO Analyzer — Project Plan

> **2026-07-14: this repo (`pkatO9/IPO_Digest`) is now the single canonical repo for the project.** An earlier attempt duplicated the work into a separate `Aniruddh1210/IPO-Analyzer` repo — that's no longer used; don't push there. This file and `RESEARCH_ADDENDUM.md`/`CRITERIA_SPEC.md` were copied over from it so all planning context lives in one place going forward.

## 0. Status update (2026-07-13) — we're building on top of an existing codebase now

One of us (pkatO9) independently built [`IPO_Digest`](https://github.com/pkatO9/IPO_Digest) — a working Telegram bot doing the GMP-scrape-and-alert part of this plan, using the *same* investorgain.com JSON API discovery from §4 below (found independently, not copied — see chat history). Rather than build the scraper from scratch per §6/§7 below, **we merged that codebase into this repo** (`scraper/`, `deploy/`) and are extending it. Sections 2–5 below (scoring criteria, competitive landscape, reusable repos, WhatsApp research) are still accurate background; §6/§7's from-scratch architecture is superseded by what's actually in `scraper/` now — see the up-to-date picture below.

**What's actually built and tested (real Postgres, real live investorgain.com scrape, all 64 tests passing):**
- `scraper/app/fetcher.py` + `parser.py` — investorgain.com JSON scraping, including GMP *and* GMP% (added — the sheet's "50%+ is exceptionally strong" language needs the percentage, not the raw rupee value, to be comparable across price bands).
- `scraper/app/scoring.py` — the weighted scoring engine (§2 below), implemented so criteria without a data source are excluded from the average rather than scored as 0 (see `pending_criteria` / `skipped_no_data` in the digest output). **Only GMP has a real scorer right now** — everything else in §2 is configured with its sheet weight but not yet wired to data.
- `scoring_weights` DB table, seeded from §2's weights via migration `0003`.
- `GET/PUT /weights` + a plain-HTML/JS page at `GET /weights/ui` — edit any weight, it saves and takes effect on the very next `/digest` call, no restart. This answers open question 1 below in practice: **weights don't need to sum to 1.0** — the scorer divides by the sum of weights that actually had data, so any relative values work.
- `GET /digest` now returns `score`, `verdict` (strong_apply/apply/watch/avoid/unscored), `weight_coverage`, and `allotment_odds` (the `1/subscription-multiple` heuristic from §4) per IPO, plus top-level `pending_criteria`.
- Telegram message format (`deploy/n8n/format-digest.js`) updated to show the verdict + score + allotment odds + GMP%.

**Update (2026-07-14) — NSE integration + dashboard, on a second branch (`dashboard-and-nse-integration`, stacked on `scoring-engine-and-weights-ui`):**
- `scraper/app/nse.py` — calls NSE's own `ipo-detail` API directly (matched to each investorgain IPO by normalized company name), pulling the RHP link, lead managers, registrar, fresh-issue/OFS split, and category-wise QIB/NII/Retail subscription multiples. Best-effort: if NSE is down or doesn't list an IPO, that IPO's NSE fields are just `null`, the rest of the digest still works.
- Two more real scorers: `qib_subscription` and `size_type` (fresh vs. OFS). Both have `has_scorer=True` but weight left at **0.0** deliberately — capable of contributing, but the team decides the actual weight via `/weights/ui` rather than a default being picked for them.
- `GET /dashboard` — the actual "show it all at a glance" UI requested: every IPO as a card (score/verdict, GMP, subscription breakdown, RHP link, lead managers/registrar, a collapsible panel with every raw NSE field), plus a banner listing exactly which criteria aren't automated yet. See `CRITERIA_SPEC.md` for the full per-criterion sourcing spec and an honest automatability read (three tiers: NSE-only quick wins, RHP+LLM-extraction needed, and genuinely-hard-to-automate ones like broker research).
- Deployment is intentionally not decided yet (discussed 2026-07-14) — DEPLOY.md already targets a Docker-Compose VPS, not serverless; Cloudflare Workers/Pages can't run this stack as-is. Revisit once the team wants to have that conversation.

**Still not built:** WhatsApp delivery (still Telegram-only), RHP content extraction (the link is fetched, reading it isn't), and the Bucket B/C criteria from `CRITERIA_SPEC.md` (business quality, financial growth, industry outlook, promoter/governance legal checks, media/broker research, market conditions, valuation vs peers) — all configured in `scoring_weights` but excluded from the score until each gets a real data source.

---

## 1. What we're building

A daily automated pipeline that:
1. Scrapes ongoing/upcoming IPO data from public sources (GMP, subscription numbers, anchor investor details, dates, RHP info).
2. Runs it through a weighted scoring model (our own criteria — see §2) to spit out an "Apply / Avoid / Watch" call per IPO.
3. Sends the three of us a daily WhatsApp message (Tijori-style) with the summary, so nobody has to manually open Investorgain/Chittorgarh every morning.

This is v0 — rough weights, rough architecture, meant to be iterated on as we see real IPOs come through.

---

## 2. Scoring model (from our Excel, normalized)

Source: `IPO Main Research Point.xlsx`. Raw weights currently sum to **1.10**, not 1.0 — fine for a draft, but we should normalize (divide each by 1.1) once we lock the model, or explicitly treat one factor as a non-additive modifier (see Market Conditions below).

| # | Factor | Weight | Notes from sheet | Status |
|---|--------|--------|-------------------|--------|
| 3 | **GMP** (Grey Market Premium) | **0.50** | Trend over 5–7 days; short-term target | Dominant factor — needs historical tracking, not just a snapshot |
| 5 | Anchor Investors | 0.10 | Big names bidding day before listing; 30-day lock-in; long-term signal | |
| 7 | IPO Use of Funds | 0.10 | From RHP — debt repayment vs. expansion (finalized vs. "on plan") | Needs RHP text/PDF parsing eventually — manual for now |
| 10 | Promoter & Governance | 0.10 | Pre/post holding %, promoter image, is promoter *selling* (OFS = red flag) | |
| 13 | Media/Broker/Independent Research | 0.10 | S P Tulsian, Chittorgarh, Finology Ticker calls | Likely manual/qualitative input, not scrapable cleanly |
| 4 | Valuation vs Peers | 0.05 | P/E, EV/EBITDA, P/S, P/B vs sector comps | |
| 8 | Business Quality | 0.05 | (undefined in sheet — needs a rubric) | Open question |
| 9 | Financial Growth | 0.05 | Rev/profit growth vs. valuation ask; cash-rich vs. debt-laden | |
| 11 | Industry Outlook | 0.05 | Sector slowdown/tailwind, differentiation | |
| 2 | Retail/HNI/QIB subscription pattern | *(blank)* | Compound heuristic: "GMP 50%+ AND NII low AND QIB very strong AND Retail extremely high" | This reads as a **rule/flag**, not a linear weight — probably belongs in a separate "sanity check" layer over the weighted score |
| 6 | QIB Subscription | *(blank)* | Institutional due diligence proxy, long-term signal | Needs its own weight |
| 1 | Size/Type (SME vs Mainboard) | *(blank)* | | Probably a **segmentation** field (different weight profiles for SME vs Mainboard) rather than a scored factor |
| 12 | Market Conditions | **"Outlook"** (not numeric) | Nifty, VIX, FII flows, global markets | Reads like this should be a **multiplier/dampener** on the final score (e.g. ×0.9 in a risk-off market) rather than an additive weight — worth deciding explicitly |

**Decisions to make before coding the scorer** (flagging now so we don't guess):
- Normalize weights to sum to 1.0, or intentionally let them sum to 1.1?
- Is Market Conditions a multiplier on final score, or should it just get a normal weight?
- Is the Retail/HNI/QIB subscription pattern a hard override rule (e.g., "if all four conditions hit, force score to Strong Apply regardless of other factors") or just another weighted input?
- Fill in blank weights for Size/Type, QIB Subscription.
- Define a concrete rubric for "Business Quality" (currently just a label with no criteria) — otherwise it can't be scored consistently.

---

## 3. Competitive landscape — does this already exist?

Researched GitHub + web before starting. Short answer: **the data feeds are well covered for free elsewhere, but the specific combo (weighted score + WhatsApp delivery) doesn't appear to exist as a finished product.**

- Free Telegram channels already broadcast daily GMP/subscription numbers (IPO Ji, IPO Premium, IPO Watch, News_ipo) — same raw data we'd scrape, no scoring layer.
- "Tijori Alerts" does WhatsApp updates but for general stock/corporate events, not IPO GMP scoring.
- No Groww/INDmoney/IPO Central bot does "WhatsApp + weighted apply/avoid score." Some sites (ipomarket.in) advertise an "algorithmic IPO Score" but don't disclose the formula — so even the idea has precedent, just not open/transparent.
- **Conclusion:** worth building. We're not duplicating a free existing tool; we're mainly saving ourselves the manual GMP/subscription lookup + adding a transparent, tunable scoring layer neither Telegram channels nor Groww-style scores give you.

---

## 4. Reusable code found on GitHub

| Repo | What it gives us | Caveats |
|---|---|---|
| [`iamsharmaapoorv/ipo-gmp-scraper`](https://github.com/iamsharmaapoorv/ipo-gmp-scraper) | **Best starting template.** Scrapes `ipowatch.in`'s GMP table with plain `requests` + `BeautifulSoup` (no headless browser needed — static HTML table). Filters IPOs closing today with gain ≥10%. Ships a working **GitHub Actions cron workflow** (`.github/workflows/scraper.yml`) that we can basically copy for our own daily scheduling. Currently posts to Telegram — we'd swap that call for WhatsApp. | Unlicensed — re-implement rather than vendor wholesale, but the *approach* (static HTML on ipowatch.in + GH Actions cron) is directly worth copying. |
| [`Amaan-Mark14/github_actions_ipo`](https://github.com/Amaan-Mark14/github_actions_ipo) | Confirms `investorgain.com` needs a **headless browser** (Selenium) — it's a Next.js app whose GMP table is client-rendered, not present in raw HTML. This repo scrapes it successfully with Selenium + GitHub Actions, which tells us the approach works and is CI-runnable (Selenium in GH Actions, no persistent server needed). | Also unlicensed; use as proof-of-concept for the Selenium+CI pattern, not verbatim code. |
| [`VI5HU17/IPO-Intelligence-Terminal`](https://github.com/VI5HU17/IPO-Intelligence-Terminal) | Has a "verdict" concept worth stealing conceptually: Rocket/Steady/Cautious labels driven by subscription multiple, and **allotment-probability ≈ 1/subscription-multiple** — a nice cheap heuristic for "odds you'll actually get shares," which our scorer should probably surface alongside the apply/avoid call. | **Anti-pattern to avoid**: its scraper silently falls back to hardcoded fake GMP/subscription numbers when the live scrape fails. We must fail loudly (skip the IPO / flag "data unavailable" in the WhatsApp message) rather than ever send fabricated numbers. |
| `Utsav173/ipo-gmp-pro`, `Utsav173/pro-ipo` | Both route through third-party scraper proxies (a Cloudflare Worker, "Varise") instead of scraping directly — the Worker is now dead (404). Confirms everyone hits the same JS-rendering wall on investorgain/chittorgarh; not otherwise reusable. | Proxy dependency is a fragility lesson — don't depend on someone else's undocumented scraper-as-a-service. |

~~No public JSON/REST API exists for investorgain.com~~ — **update, see `RESEARCH_ADDENDUM.md`:** investorgain.com actually has an internal JSON backend (`webnodejs.investorgain.com`) that a repo called `DewanshNehra/ipotrackr` reverse-engineered and calls directly with plain `fetch`, no browser needed. Confirmed live (HTTP 200, structured JSON) — the exact URL path segments in that repo are stale, but the pattern is real and worth re-capturing from a browser's Network tab. This means **no headless browser is needed at all** for investorgain.com. chittorgarh.com still has no known free API — the only wrapper found is paid (Parse.bot, ~$30–100/mo), not worth it at our scale.

Also found `bshada/nse-bse-api` (MIT-licensed) — a maintained TypeScript client for NSE's *own* official IPO endpoints (current/upcoming/past IPOs, IPO detail). Good authoritative source for calendar/dates/price-band/issue-size, complementing (not replacing) the GMP scrape, since NSE itself never publishes grey-market data.

**Net takeaway:** fork the ipowatch.in scraping + GH Actions cron pattern from `ipo-gmp-scraper` for GMP (fast to build), call investorgain.com's JSON backend directly for GMP+subscription once we've re-captured current path params, use `nse-bse-api` for official calendar/dates data, and never silently fabricate data on scrape failure. **No Selenium/Playwright needed anywhere** — see `RESEARCH_ADDENDUM.md` for full detail on this second batch of repos.

---

## 5. WhatsApp delivery — recommendation

Researched official API, Twilio, and unofficial libraries for sending a daily message to exactly 3 known numbers.

**Recommendation: Meta WhatsApp Cloud API, in test mode.**
- Every Meta developer app gets a **free test WhatsApp number** that can message up to **5 manually-verified recipients** with **unlimited messages** — covers the 3 of us exactly, no business verification needed.
- Quick-start tokens expire in 24h, but a **permanent System User token** is free and takes a few extra clicks in Meta Business Manager — needed for an unattended daily cron job.
- Since it's a business-initiated daily message (not a reply within a 24h customer-service window), it needs one **pre-approved message template** — a lightweight, usually-automated Meta review, not full business verification.
- Cost: billed per-message since mid-2025. India utility-template rate ≈ ₹0.145/message → **~₹0.45/day for all 3 of us**, i.e. under $2/year. Trivial.
- Zero ban risk (it's the official API), unlike the alternative below.

**Alternative considered: Baileys** (Node.js, direct WhatsApp multi-device protocol, no browser) — actively maintained (v7, 10k+ stars), lighter than `whatsapp-web.js`, and the most common choice for "personal bot to a few numbers" projects. Real but low ban risk since it's reverse-engineered and against WhatsApp ToS — usable, but I'd keep it as a fallback rather than the default, since the official API is genuinely free at our volume and removes that risk entirely.

**Ruled out:** Twilio (adds cost + a second account with no real benefit over calling Meta directly at this scale), `pywhatkit` (documented cases of silently failing to send in unattended/headless runs — unsuitable for a cron job).

**Worth mentioning:** Telegram Bot API would be trivially easier (no template approval, no per-message cost, ever) if any of the three of us is open to a Telegram group instead of/alongside WhatsApp. Not pushing this since WhatsApp was the explicit ask, but it's a good fallback if template approval or the test-number recipient cap ever becomes annoying.

---

## 6. Proposed architecture (v0)

```
ipo-analyzer/
├── scrapers/
│   ├── ipowatch.py          # GMP — static HTML, requests+BeautifulSoup
│   ├── investorgain.py      # GMP + subscription % — direct JSON calls to webnodejs.investorgain.com (add in phase 2)
│   └── nse.py               # official calendar/dates/price-band — via nse-bse-api (MIT) or a Python equivalent
├── scoring/
│   ├── weights.yaml          # editable weights, matches §2 table — no code change needed to retune
│   └── scorer.py             # weighted sum + Market Conditions multiplier + subscription-pattern override rule
├── notify/
│   └── whatsapp.py           # Meta Cloud API client, builds daily template message
├── data/
│   └── history/               # daily JSON snapshots per IPO — needed for GMP 5–7 day trend
├── main.py                    # orchestrates: scrape → score → notify
└── .github/workflows/
    └── daily.yml              # cron trigger, e.g. 8:00 IST daily
```

- **Language:** Python — matches the most reusable prior art (`ipo-gmp-scraper`) and has the best scraping/HTTP ecosystem.
- **Storage:** flat JSON snapshots per day, committed to the repo (or a `data` branch) — cheap, human-readable, and gives us the GMP trend history the scoring model needs (§2, GMP factor) without standing up a database.
- **Scheduling:** GitHub Actions cron — free, no server to maintain, and there's already a working template for this exact scrape+notify pattern.
- **Config-driven weights:** keep `weights.yaml` separate from scoring logic so we can retune without touching code — important since the Excel weights are explicitly a rough draft.

---

## 7. Phased build plan

**Phase 1 — MVP (GMP only, manual trigger)**
- Adapt `ipo-gmp-scraper`'s ipowatch.in scraping for GMP + listing dates.
- Hardcode the 3 recipient numbers, get Meta test number + template approved.
- Score = GMP trend only (rest of weights deferred). Manual `python main.py` run to validate output format.

**Phase 2 — Full scoring inputs**
- Add investorgain.com scraping (Selenium) for subscription % (retail/HNI/QIB), anchor investor names.
- Implement `weights.yaml`-driven scorer per §2, including the subscription-pattern override rule and Market Conditions multiplier once we've decided how those should behave.
- Start persisting daily snapshots to `data/history/` for the GMP trend calc.

**Phase 3 — Automate**
- Move to GitHub Actions daily cron.
- Fail-loud on scrape errors (message says "data unavailable for X," never fabricated numbers — see §4 anti-pattern).

**Phase 4 — Qualitative/manual inputs**
- RHP fetching is solved: NSE's own `ipo-detail` API returns a direct, reliable link (`RHP_{SYMBOL}.zip`) for every IPO's Red Herring Prospectus — no scraping/guessing needed (see `RESEARCH_ADDENDUM.md`). What's not solved is reading it: turning the "Objects of the Issue" chapter into a "70% debt repayment / 30% expansion" style answer needs an LLM reading step, since the format varies per company.
- Business Quality rubric, Media/Broker sentiment (S P Tulsian, Finology Ticker, Chittorgarh's own reviewer ratings) still don't scrape cleanly — they're free text or paywalled. Decide whether to add a lightweight manual override step (e.g., a small YAML file we hand-edit for the day's IPOs) or an LLM-summarization step, since these carry 0.10–0.05 weight each and can't be automated the same way as GMP.

**Phase 5 — Iterate**
- After a few real IPO cycles, revisit weights based on how the score actually predicted listing gains — this is explicitly a "build and iterate" project per the brief.

---

## 8. Open questions for the three of us

1. ~~Normalize weights to 1.0, or leave at 1.10 intentionally?~~ **Resolved by implementation:** doesn't matter — the scorer weighted-averages over whatever criteria have data that day, so weights only need to be relative to each other, not sum to any fixed total. Adjust freely via `/weights/ui`.
2. Market Conditions: multiplier or additive weight?
3. Subscription pattern (retail/HNI/QIB compound condition): hard override or normal weighted input?
4. Business Quality: what's the actual rubric? (Currently a label with no criteria in the sheet.)
5. Fill blank weights: Size/Type, QIB Subscription.
6. Who owns the Meta Business Manager account / test number setup?
7. SME IPOs — same scoring model as Mainboard, or a separate profile (sheet's Size/Type row hints this might need its own weight/segmentation)?
