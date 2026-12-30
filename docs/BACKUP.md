# Backup and restore

Your shop data is the one thing you cannot rebuild. Take a backup before every update and at least once a week.

## Take a backup

SQLite (the default):

    cd backend
    python scripts/backup.py --keep 14

This copies the live database into `backend/backups/` with a time stamp and keeps the newest 14. It is safe to run while the
app is running, and it checks the copy before it finishes.

Postgres or Supabase (when `DATABASE_URL` is set):

    python scripts/backup.py --keep 14

This needs `pg_dump` (the PostgreSQL client tools). The result is a compressed `.sql.gz` file.

To run it every night on your own computer or server, add this line with `crontab -e`:

    30 2 * * *  cd /path/to/smart-dukandar/backend && python scripts/backup.py --keep 14

Supabase also keeps its own daily backups on paid plans. A free project does not, so use the script and keep the file
somewhere that is not the same machine (your own computer, Google Drive).

## Restore

1. Stop the app.
2. SQLite: copy the backup file over `dukandar.db` (or the path in `DUKANDAR_DB`).
   Postgres: `gunzip -c backups/dukandar-XXXX.sql.gz | psql "$DATABASE_URL"` into an empty database.
3. Start the app. Missing columns from a newer version are added automatically at start.
4. Sign in and check the last sale and the cash drawer.

Test a restore once on a spare copy, before you need it.

## What the app cleans up by itself

At start the app deletes technical records only: AI usage rows older than 400 days, login history older than 180 days and
used idempotency keys older than 3 days. Sales, stock, customers and ledgers are never deleted automatically.

## Customers who leave

A shopkeeper can download all of their data as a zip of CSV files and delete their account completely from
Settings, Security and data. Take a backup first if you want to keep your own copy for legal reasons.
