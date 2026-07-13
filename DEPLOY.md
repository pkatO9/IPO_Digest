# IPO Digest — Deployment Runbook (Azure VM)

Follow these steps in order on a **fresh Ubuntu 24.04 Azure VM**. Everything
after VM creation and DNS is scripted.

## 1. Create the VM (Azure portal, manual)

- **Size:** `Standard_B2s` minimum (2 vCPU / 4 GB — n8n + Postgres + builds
  need the headroom).
- **Image:** Ubuntu Server 24.04 LTS.
- **Public IP:** Standard SKU, **Static** (DNS points at it; don't let it change).
- **NSG inbound rules:** allow TCP **22** (ideally restricted to your IP),
  **80**, and **443**. Nothing else. The provisioning script enforces the same
  three ports again on the host with ufw.
- **Auth:** SSH public key (e.g. as user `azureuser`).

## 2. DNS (manual, before first deploy)

Create an **A record** for your n8n domain (e.g. `n8n.example.com`) pointing
at the VM's public IP. Verify before deploying, because Caddy requests the
Let's Encrypt certificate on first startup and needs the domain to resolve:

```bash
dig +short n8n.example.com   # must print the VM's public IP
```

## 3. Clone the repo

SSH in as the admin user and clone:

```bash
ssh azureuser@<vm-ip>
git clone <your-repo-url> ~/IPO_Digest
```

## 4. Provision the VM (once)

```bash
cd ~/IPO_Digest
sudo bash deploy/scripts/provision.sh
```

This installs Docker Engine + Compose plugin, creates a non-root `deploy`
user in the `docker` group (reusing your SSH key), locks ufw down to
22/80/443, and enables unattended security upgrades. Re-running it is safe.

Move the repo to the deploy user and reconnect as it:

```bash
sudo mv ~/IPO_Digest /home/deploy/ && sudo chown -R deploy:deploy /home/deploy/IPO_Digest
exit
ssh deploy@<vm-ip>
```

## 5. Populate `.env` on the server (never committed)

```bash
cd ~/IPO_Digest/deploy
cp .env.example .env
```

Edit `.env`:

- `N8N_DOMAIN=n8n.example.com` (your real domain, no scheme)
- `WEBHOOK_URL=https://n8n.example.com/`
- `N8N_ENCRYPTION_KEY=$(openssl rand -hex 32)` — generate once, back it up
  (e.g. a password manager), and **never change it** afterwards
- `POSTGRES_PASSWORD` — a strong generated password

`.env` is gitignored; it lives only on the server.

## 6. Deploy

```bash
~/IPO_Digest/deploy/scripts/deploy.sh
```

The script pulls git, pulls pinned images, builds the scraper, starts
everything, and waits for all healthchecks; it ends with `DEPLOY OK` or a
per-service failure summary. Re-run it for every subsequent release — it's
idempotent.

## 7. Smoke-test checklist

Run each of these after `DEPLOY OK`:

```bash
cd ~/IPO_Digest/deploy

# 1. Scraper health (scraper is internal-only, so exec into the container)
docker compose exec ipo-scraper python -c \
  "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/health').read().decode())"
# expect: {"status":"ok","version":"..."}

# 2. Digest end-to-end (scrapes live, writes to Postgres, returns JSON)
docker compose exec ipo-scraper python -c \
  "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/digest', timeout=30).read().decode())"
# expect: {"date":"...","groups":[...]} — empty groups is OK, an error is not

# 3. Certificate is real Let's Encrypt, not self-signed
curl -svI "https://$(grep '^N8N_DOMAIN=' .env | cut -d= -f2)" 2>&1 | grep -E 'issuer|HTTP/'
# expect: issuer contains "Let's Encrypt" and an HTTP 200
```

4. Open `https://<your-domain>` in a browser — no certificate warning, n8n
   loads, first-login owner setup works (see README.md), and after importing
   the workflow (deploy/n8n/ipo-digest-workflow.json) a manual "Execute
   Workflow" posts to Telegram.

## 8. Backups

`deploy/scripts/backup.sh` dumps both databases (`n8n`, `ipodigest`) with
`pg_dump`, gzipped to `~/backups/ipodigest/` (`<db>_<YYYY-MM-DD>.sql.gz`),
and deletes files older than 7 days. Install the daily cron as the deploy
user (03:30 IST, well clear of the 12:00 digest):

```bash
( crontab -l 2>/dev/null | grep -v backup.sh; \
  echo '30 3 * * * /home/deploy/IPO_Digest/deploy/scripts/backup.sh >> /home/deploy/backups/backup.log 2>&1' ) | crontab -
crontab -l   # verify
```

Run it once by hand first: `~/IPO_Digest/deploy/scripts/backup.sh`.

### Restore

```bash
cd ~/IPO_Digest/deploy
docker compose stop n8n ipo-scraper   # nothing writing during restore

# recreate the database, then load the dump (repeat for ipodigest)
docker compose exec -T postgres sh -c 'dropdb -U "$POSTGRES_USER" --if-exists n8n && createdb -U "$POSTGRES_USER" n8n'
gunzip -c ~/backups/ipodigest/n8n_<date>.sql.gz | docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d n8n'

docker compose start n8n ipo-scraper
```

Note: a restored n8n database is only useful together with the matching
`N8N_ENCRYPTION_KEY` — stored credentials are unreadable without it. Backups
stay on the VM's disk; copying them off-host is out of scope here.

## Day-2 quick reference

| Task              | Command                                              |
| ----------------- | ---------------------------------------------------- |
| Redeploy          | `~/IPO_Digest/deploy/scripts/deploy.sh`              |
| Service status    | `cd ~/IPO_Digest/deploy && docker compose ps`        |
| Logs              | `docker compose logs -f --tail 100 <service>`        |
| Manual backup     | `~/IPO_Digest/deploy/scripts/backup.sh`              |
| Restart a service | `docker compose restart <service>`                   |
