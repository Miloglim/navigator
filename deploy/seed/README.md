# Ledger migration seed

Place the one-time SQLite source as `freight_manual.db` in this directory, then run:

```text
docker compose --profile tools run --rm migrate-ledger
```

The migration is idempotent only for an empty target. Do not use `--replace-target` against a live database without an explicit maintenance window and backup.
