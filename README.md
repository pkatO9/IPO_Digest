# IPO Digest

Scrapes Indian IPO data (calendar, GMP) daily and sends a summary to a Telegram
group. n8n orchestrates the schedule and messaging; a Python FastAPI service
does the scraping (logic TBD); Postgres stores state; Caddy terminates HTTPS.

## Repo layout

```
scraper/    FastAPI service (Python 3.12, uv, multi-stage Dockerfile)
deploy/     docker-compose.yml, Caddyfile, postgres init, .env.example
```

## Architecture

Four containers on one internal Docker network:

| Service       | Image            | Exposed                                  |
| ------------- | ---------------- | ---------------------------------------- |
| `caddy`       | caddy:2.10.0     | 80/443 (only public entry point)         |
| `n8n`         | n8nio/n8n:1.94.1 | via Caddy at `https://$N8N_DOMAIN`       |
| `ipo-scraper` | built locally    | internal only: `http://ipo-scraper:8000` |
| `postgres`    | postgres:16.9    | internal only                            |

Postgres hosts two databases: `n8n` (n8n's own) and `ipodigest` (scraper state),
both created automatically on first startup.

## Local dev quickstart

```bash
cd deploy
cp .env.example .env
```

Generate the n8n encryption key and put it in `.env`:

```bash
openssl rand -hex 32
```

Set a `POSTGRES_PASSWORD`, keep `N8N_DOMAIN=localhost` for local dev, then:

```bash
docker compose up -d
docker compose ps          # wait until every service is "healthy"
```

To hit the scraper from the host (it's internal-only by default):

```bash
cp docker-compose.override.yml.example docker-compose.override.yml
docker compose up -d
curl http://localhost:8000/health   # -> {"status":"ok","version":"0.1.0"}
```

## First login to n8n

1. Open `https://localhost` (locally Caddy signs with its own CA, so the
   browser shows a certificate warning — accept it; on a real domain you get a
   proper Let's Encrypt certificate).
2. n8n asks you to create the owner account: email, name, password.
3. Done — n8n is already connected to Postgres (`docker compose logs n8n`
   shows the `postgresdb` connection), workflows and credentials survive
   container restarts via the `n8n_data` and `postgres_data` volumes.

Inside workflows, call the scraper at `http://ipo-scraper:8000`.

## The digest workflow

A ready-made workflow lives at
[deploy/n8n/ipo-digest-workflow.json](deploy/n8n/ipo-digest-workflow.json):
Schedule (12:00 IST) → GET `http://ipo-scraper:8000/digest` → IF any active
IPOs → format → Telegram to the group, with the HTTP node's error output wired
to a Telegram DM to you (a 502 from the scraper fails the node and takes that
branch; "no active IPOs" is a normal 200 and posts a short note instead).

To set it up:

1. In n8n: **Workflows → ⋯ → Import from File** and pick the JSON.
2. Create the Telegram credential once (**Credentials → New → Telegram**),
   paste the bot token from @BotFather — n8n's encrypted store is the only
   place this token lives. Select that credential in all three Telegram nodes.
3. Replace the placeholder chat IDs: `REPLACE_WITH_GROUP_CHAT_ID` in
   "Send digest to group" and "Send 'no IPOs' note" (the group's `-100...` ID),
   and `REPLACE_WITH_YOUR_PERSONAL_CHAT_ID` in "Alert me on failure". To find
   them: add the bot to the group / DM it once, then open
   `https://api.telegram.org/bot<TOKEN>/getUpdates` and read `chat.id`.
4. Test before activating: click **Execute Workflow** and inspect each node's
   output; temporarily break the HTTP Request URL and execute again to confirm
   the failure DM reaches you; restore the URL, then toggle **Active**.

The 12:00 IST schedule relies on the workflow timezone (set in the JSON) and
`GENERIC_TIMEZONE=Asia/Kolkata` from the compose file.

## Running the scraper tests

```bash
cd scraper
uv run pytest
```

Parser/classification tests run standalone. The persistence/digest integration
tests need a real Postgres: with Docker available they spin one up via
testcontainers automatically; otherwise point them at any reachable server
with `SCRAPER_TEST_DATABASE_URL=postgresql+asyncpg://user:pass@host:port/dbname`
(the suite runs Alembic migrations and truncates `ipo_snapshots` between tests —
use a dedicated test database). Without either, those tests skip.

## Production (Azure VM)

See [DEPLOY.md](DEPLOY.md) for the full runbook: VM sizing/NSG, DNS, one-time
provisioning (`deploy/scripts/provision.sh`), deploys (`deploy/scripts/deploy.sh`),
smoke tests, and backups (`deploy/scripts/backup.sh`). Key points:

- In `deploy/.env` set `N8N_DOMAIN=your.domain.tld` and
  `WEBHOOK_URL=https://your.domain.tld/`; Caddy handles Let's Encrypt
  automatically once DNS points at the VM.
- Do **not** copy the compose override file — the scraper stays internal.

**Never change `N8N_ENCRYPTION_KEY` after first startup** — credentials saved
in n8n become undecryptable.
