-- This script runs automatically on the FIRST start of a fresh Docker volume.
-- It sets the postgres password explicitly to match DATABASE_URL in .env.
--
-- Why needed: Docker Desktop on Windows with WSL2 sometimes does not apply
-- the POSTGRES_PASSWORD environment variable from docker-compose.yml on first
-- init. This script is a reliable workaround.
--
-- It is safe to re-run: ALTER USER is idempotent.

ALTER USER postgres WITH PASSWORD 'postgres';
