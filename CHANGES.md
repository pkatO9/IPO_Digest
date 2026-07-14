# What's new on this branch

Built on top of the existing scraper — GMP scraping, trends, and Telegram
delivery are untouched. This adds the scoring/decision layer plus a way to
tune it without redeploying.

## Summary

- **GMP% now parsed**, not just the rupee value (site was already sending it,
  parser just dropped it). Needed because a flat rupee GMP isn't comparable
  across IPOs at different price bands — percent is.
- **New weighted scoring engine** (`app/scoring.py`) — turns each IPO into a
  score (0-100), a verdict (`strong_apply` / `apply` / `watch` / `avoid` /
  `unscored`), and an allotment-odds estimate (`1 / subscription multiple`).
  Only GMP has a real scorer wired up right now — every other criterion
  (anchor investors, RHP use-of-funds, promoter/governance, valuation,
  business quality, financial growth, industry outlook, media/broker
  research, market conditions, subscription pattern) is configured with a
  weight but deliberately **excluded** from the score until it has a real
  data source — never silently scored as 0.
- **`scoring_weights` DB table** (migration `0003`), seeded from the group's
  own weighting sheet.
- **`GET/PUT /weights`** + a dependency-free **`GET /weights/ui`** page —
  edit a weight, it saves and takes effect on the very next `/digest` call.
  No restart needed. Weights don't need to sum to 1.0 — the score is a
  weighted average over whatever criteria actually have data, so the numbers
  just need to be relative to each other.
- **`/digest` and the Telegram message** now show the verdict, score,
  GMP%, and allotment odds per IPO, plus which criteria are still unscored.
- **~20 new tests** (scoring logic, GMP% parsing, `/weights` endpoints) —
  64/64 passing, including a live smoke test against the real
  investorgain.com feed (not just the fixture).

## New/changed files

```
scraper/
├── app/
│   ├── scoring.py            NEW  weighted scoring engine
│   ├── weights_ui.html       NEW  plain HTML/JS weight-adjustment page
│   ├── db_models.py          + ScoringWeight table, gmp_percent column
│   ├── digest.py             now computes score/verdict per IPO
│   ├── main.py                + GET/PUT /weights, GET /weights/ui
│   ├── models.py              + IPO.gmp_percent
│   ├── parser.py              GMP% extraction (was discarded before)
│   ├── repository.py          + list_weights / update_weight
│   └── schemas.py             + score/verdict/weight_coverage/allotment_odds
├── migrations/versions/
│   ├── 0002_add_gmp_percent.py         NEW
│   └── 0003_create_scoring_weights.py  NEW (seeds weights from the sheet)
└── tests/
    ├── test_scoring.py       NEW
    ├── conftest.py            resets scoring_weights between tests
    ├── test_digest.py         + score/weights assertions
    └── test_parser.py         + gmp_percent assertions

deploy/n8n/
├── format-digest.js          shows verdict/score/GMP%/allotment odds
└── ipo-digest-workflow.json  re-injected from format-digest.js
```

## Still open

- WhatsApp delivery (Telegram only for now)
- NSE integration for official calendar/RHP/richer subscription data
- Every non-GMP scoring criterion above needs a real data source before it
  starts affecting the score
