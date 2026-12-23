#!/usr/bin/env bash
# Idempotent DB bootstrap + migration runner.
# - Waits for postgres
# - If alembic_version table missing but legacy schema present, stamps the matching baseline
# - Runs `alembic upgrade head` (each migration runs in its own transaction)
# - Execs the passed CMD (uvicorn, gunicorn, worker, ...)
set -euo pipefail

cd /app

if [[ "${SKIP_MIGRATIONS:-0}" == "1" ]]; then
  echo "[migrate] SKIP_MIGRATIONS=1; skipping bootstrap"
  exec "$@"
fi

echo "[migrate] waiting for database..."
python - <<'PY'
import os, time, asyncio, sys
import asyncpg

url = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")

async def wait():
    for i in range(60):
        try:
            conn = await asyncpg.connect(url)
            await conn.close()
            return
        except Exception as e:
            print(f"[migrate] postgres not ready ({e}); retrying...", flush=True)
            await asyncio.sleep(2)
    print("[migrate] postgres unreachable", file=sys.stderr)
    sys.exit(1)

asyncio.run(wait())
PY

echo "[migrate] bootstrapping alembic state if needed..."
python - <<'PY'
import os, asyncio
import asyncpg

url = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")

# Map: if these tables exist (legacy create_all bootstrap) but no alembic_version,
# stamp to this revision. Pick the highest revision whose schema is already present.
BASELINE_PROBES = [
    ("005_waitlist_entries", "waitlist_entries"),
    ("004_email_notification", None),  # column probe handled below
    ("003_analysis_logs", "analysis_logs"),
    ("002_embeddings", "embeddings"),
    ("001_initial", "users"),
]

async def detect():
    conn = await asyncpg.connect(url)
    try:
        has_alembic = await conn.fetchval(
            "SELECT to_regclass('public.alembic_version') IS NOT NULL"
        )
        if has_alembic:
            print("[migrate] alembic_version present; skipping baseline stamp")
            return None

        present = {}
        for rev, table in BASELINE_PROBES:
            if table is None:
                continue
            present[rev] = await conn.fetchval(
                "SELECT to_regclass($1) IS NOT NULL", f"public.{table}"
            )
        # email_notification_enabled column probe for 004
        has_email_col = await conn.fetchval(
            """
            SELECT EXISTS (
              SELECT 1 FROM information_schema.columns
              WHERE table_name='users' AND column_name='email_notification_enabled'
            )
            """
        )
        present["004_email_notification"] = bool(has_email_col)

        # Walk highest → lowest, return first matching baseline
        for rev, _ in BASELINE_PROBES:
            if present.get(rev):
                return rev
        # Nothing exists → fresh DB
        return "FRESH"
    finally:
        await conn.close()

baseline = asyncio.run(detect())
if baseline is None:
    pass
elif baseline == "FRESH":
    print("[migrate] fresh database detected; alembic upgrade will create schema")
else:
    print(f"[migrate] legacy schema detected; stamping baseline={baseline}")
    import subprocess
    subprocess.check_call(["alembic", "stamp", baseline])
PY

echo "[migrate] running alembic upgrade head..."
alembic upgrade head

echo "[migrate] starting: $*"
exec "$@"
