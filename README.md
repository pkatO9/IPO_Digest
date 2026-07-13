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

## Production (Azure VM)

- Point your domain's DNS at the VM, open ports 80/443.
- In `deploy/.env` set `N8N_DOMAIN=your.domain.tld` and
  `WEBHOOK_URL=https://your.domain.tld/`.
- Do **not** copy the compose override file — the scraper stays internal.
- `docker compose up -d`; Caddy fetches and renews certificates automatically.

**Never change `N8N_ENCRYPTION_KEY` after first startup** — credentials saved
in n8n become undecryptable.
