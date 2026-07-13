#!/bin/bash
# Runs once on first startup (empty data volume). The `n8n` database is created
# by the postgres entrypoint via POSTGRES_DB; this adds the scraper's database.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
	CREATE DATABASE ipodigest;
	GRANT ALL PRIVILEGES ON DATABASE ipodigest TO "$POSTGRES_USER";
EOSQL
